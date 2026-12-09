import { useEffect, useSyncExternalStore } from 'react';
import { api, safe } from '../services/api';

// The number on "Inbox": messages from other people you have not opened, and enquiries waiting for your answer. One shared count for the top bar and
// the tab bar, refreshed once a minute while the tab is visible.
const POLL_MS = 60_000;
const listeners = new Set();
let count = 0;
let loadedFor = null;
let timer = null;

const publish = (next) => {
  if (next === count) return;
  count = next;
  listeners.forEach((listener) => listener());
};

export async function refreshUnread(token = loadedFor) {
  if (!token) return;
  const [sent, received] = await Promise.all([safe(api.sent(token)), safe(api.received(token))]);
  // Cancelled by a page change: ask again shortly rather than waiting a minute.
  if (sent.aborted || received.aborted) {
    setTimeout(() => token === loadedFor && refreshUnread(token), 800);
    return;
  }
  // A failed read leaves the last number: never turn a failure into zero.
  if (!sent.ok || !received.ok || token !== loadedFor) return;
  // An enquiry waiting for your answer counts too, even when it came without a message: that is the one
  // thing in the inbox a seller must not miss.
  const waiting = (item) => (item.status === 'PENDING' ? 1 : 0);
  publish(sent.data.reduce((sum, item) => sum + (item.unread_count || 0), 0)
    + received.data.reduce((sum, item) => sum + Math.max(item.unread_count || 0, waiting(item)), 0));
}

const subscribe = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export function useUnread(token) {
  useEffect(() => {
    if (loadedFor === token) return;
    loadedFor = token;
    clearInterval(timer);
    publish(0);
    if (!token) return;
    refreshUnread(token);
    timer = setInterval(() => document.visibilityState === 'visible' && refreshUnread(token), POLL_MS);
  }, [token]);
  return useSyncExternalStore(subscribe, () => count);
}
