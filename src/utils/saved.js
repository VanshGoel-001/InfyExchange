import { useSyncExternalStore } from 'react';

// The heart on a card. The API has no saved items, so the choice is kept on this device only.
const KEY = 'infy_saved';
const listeners = new Set();

const read = () => {
  try {
    const ids = JSON.parse(localStorage.getItem(KEY) || '[]');
    return Array.isArray(ids) ? ids : [];
  } catch {
    return [];
  }
};

let saved = read();

export function toggleSaved(id) {
  saved = saved.includes(id) ? saved.filter((value) => value !== id) : [...saved, id].slice(-200);
  try {
    localStorage.setItem(KEY, JSON.stringify(saved));
  } catch {
    // Still shows for this visit.
  }
  listeners.forEach((listener) => listener());
}

const subscribe = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export const useSaved = (id) => useSyncExternalStore(subscribe, () => saved.includes(id));
