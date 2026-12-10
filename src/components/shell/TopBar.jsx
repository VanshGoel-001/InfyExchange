import { Link, NavLink, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { SectionBoundary } from '../Section';
import NotificationBell from '../NotificationBell';
import { Button } from '../ui/index.js';
import AccountMenu from './AccountMenu';
import HeaderSearch from './HeaderSearch';
import Logo from './Logo';
import NightSwitch from './NightSwitch';
import PostMenu from './PostMenu';
import { useUnread } from '../../utils/unread';

// One persistent bar, mounted once by AppShell, so the bell never remounts between pages.
// Desktop: full bar. Tablet: search behind an icon. Phone: logo, search, Night and bell; the tab bar does the rest.
export default function TopBar() {
  const { user, token } = useAuth();
  const unread = useUnread(token);
  const { pathname } = useLocation();
  const link = ({ isActive }) => `ix-navlink${isActive ? ' is-active' : ''}`;
  return (
    <div className="ix-top" role="banner">
      <div className="ix-top-in">
        <Logo />
        <nav className="ix-nav" aria-label="Main">
          <NavLink to="/" end className={link}>Home</NavLink>
          <NavLink to="/listings" className={link}>Browse</NavLink>
          <NavLink to="/needs" className={link}>Requests</NavLink>
          <NavLink to="/inbox" className={link}>Inbox{unread > 0 && <span className="ix-badge" aria-label={`${unread} unread messages`}>{unread}</span>}</NavLink>
        </nav>
        <div className="ix-grow" />
        {/* As on the artboards, only Browse has a search field in the bar. */}
        {pathname === '/listings' && <HeaderSearch />}
        <NightSwitch />
        {user ? (
          <>
            <span className="ix-hide-phone">
              {pathname === '/needs' ? <Button to="/needs/new">Ask for something</Button> : <PostMenu />}
            </span>
            <SectionBoundary name="notifications" context="notifications" compact><NotificationBell /></SectionBoundary>
            <span className="ix-hide-phone"><AccountMenu /></span>
          </>
        ) : (
          <span className="ix-auth">
            <Link className="cm-btn cm-btn-tertiary" to="/login">Log in</Link>
            <Link className="cm-btn cm-btn-primary" to="/register">Sign up</Link>
          </span>
        )}
      </div>
    </div>
  );
}
