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
  if (['/login', '/register', '/forgot-password', '/unsubscribe'].includes(pathname)) return 'auth';
  return 'other';
};

// The layout route every page renders inside. The bar, tab bar, toast and offline notice mount once.
// A crash in a page is caught here, so the bar stays and the person can still navigate away.
export default function AppShell() {
  const { pathname } = useLocation();
  const kind = pageKind(pathname);
  // Night Cravings and the sign-in screens are full pages without the usual bar and footer.
  const own = kind === 'night' || kind === 'auth';
  return (
    <div className="ix-app" data-page={kind}>
      <a className="ix-skip" href="#content">Skip to content</a>
      <OfflineBanner />
      <RouteWatcher />
      {!own && <TopBar />}
      <Toast />
      <div id="content" tabIndex={-1} className="ix-content">
        <ErrorBoundary key={pathname} inShell>
          <Outlet />
        </ErrorBoundary>
      </div>
      {!own && <Footer />}
      {!own && <TabBar />}
    </div>
  );
}
