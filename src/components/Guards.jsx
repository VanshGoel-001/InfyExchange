import { useLayoutEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { Button, Icon } from './ui/index.js';
import { useOnline } from '../hooks/useOnline';
import { abortPendingReads } from '../services/api';
import { OFFLINE_MESSAGE } from '../utils/messages';

// Leaving a page cancels the reads it still had waiting. (A layout effect, so it runs before the new page starts its own.)
export function RouteWatcher() {
  const { pathname } = useLocation();
  useLayoutEffect(() => {
    abortPendingReads();
  }, [pathname]);
  return null;
}

// A small notice that does not block anything.
export function OfflineBanner() {
  const online = useOnline();
  if (online) return null;
  return (
    <p className="offline-banner" role="status">
      <Icon name="alert" size={16} />
      {OFFLINE_MESSAGE}
    </p>
  );
}

// Shown when someone is logged in but may not see a page (for example Admin without the admin role).
export function NoAccess() {
  return (
    <main className="sys">
      <span className="sys-icon is-warning"><Icon name="lock" size={24} /></span>
      <h1>Admins only</h1>
      <p>Your account can't open this page. If you think that's wrong, ask an admin.</p>
      <Button variant="secondary" to="/">Go to home</Button>
    </main>
  );
}
