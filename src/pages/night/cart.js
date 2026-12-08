import { useSyncExternalStore } from 'react';
import { newKey } from '../../utils/idempotency';

// The order being put together. There is no cart on the server: it lives on this device, and "Send requests"
// makes one ordinary enquiry per item. Each line keeps one Idempotency-Key, so a retry never enquires twice.
const KEY = 'infy_cart';
const listeners = new Set();

const read = () => {
  try {
    const lines = JSON.parse(localStorage.getItem(KEY) || '[]');
    return Array.isArray(lines) ? lines.filter((line) => line && line.id) : [];
  } catch {
    return [];
  }
};

let lines = read();

const save = (next) => {
  lines = next;
  try {
    localStorage.setItem(KEY, JSON.stringify(lines));
  } catch {
    // The order still works for this visit.
  }
  listeners.forEach((listener) => listener());
};

export const removeFromCart = (id) => save(lines.filter((line) => line.id !== id));

export function toggleInCart(item) {
  if (lines.some((line) => line.id === item.id)) return removeFromCart(item.id);
  const { id, title, price, owner_id, owner_name, location } = item;
  return save([...lines, { id, title, price, owner_id, owner_name, location, key: newKey() }]);
}

const subscribe = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export const useCart = () => useSyncExternalStore(subscribe, () => lines);
