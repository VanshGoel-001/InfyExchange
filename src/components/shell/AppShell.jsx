import { Suspense } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { ErrorBoundary } from '../ErrorBoundary';
import { OfflineBanner, RouteWatcher } from '../Guards';
import { Toast } from '../Ui';
import Footer from './Footer';
import TabBar from './TabBar';
import TopBar from './TopBar';

// Which artboard family a path belongs to; the CSS and the top bar read it.
export const pageKind = (pathname) => {
  if (pathname === '/') return 'home';
  if (pathname === '/listings') return 'browse';
  if (/^\/listings\/\d+$/.test(pathname)) return 'listing';
  if (pathname === '/needs') return 'requests';
  if (pathname === '/night') return 'night';
  if (pathname === '/admin' || pathname.startsWith('/admin/')) return 'admin';
  if (pathname === '/listings/new' || pathname === '/needs/new') return 'post';
  if (pathname === '/inbox') return 'inbox';
  if (pathname.startsWith('/inbox/')) return 'chat';
  if (['/login', '/register', '/forgot-password', '/unsubscribe'].includes(pathname)) return 'auth';
  return 'other';
};

// The layout route every page renders inside. The bar, tab bar, toast and offline notice mount once.
// A crash in a page is caught here, so the bar stays and the person can still navigate away.
export default function AppShell() {
  const { pathname } = useLocation();
  const kind = pageKind(pathname);
  // Moving between conversations must not remount the inbox.
  const boundary = pathname.startsWith('/inbox') ? '/inbox' : pathname.startsWith('/admin') ? '/admin' : pathname;
  // Night Cravings, posting and the sign-in screens are full pages without the usual bar and footer.
  const own = kind === 'night' || kind === 'auth' || kind === 'post' || kind === 'admin';
  return (
    <div className="ix-app" data-page={kind}>
      <a className="ix-skip" href="#content">Skip to content</a>
      <OfflineBanner />
      <RouteWatcher />
      {!own && <TopBar />}
      <Toast />
      <div id="content" tabIndex={-1} className="ix-content">
        <ErrorBoundary key={boundary} inShell>
          <Suspense fallback={<p className="page-status">Loading…</p>}>
            <Outlet />
          </Suspense>
        </ErrorBoundary>
      </div>
      {!own && <Footer />}
      {!own && <TabBar />}
    </div>
  );
}
