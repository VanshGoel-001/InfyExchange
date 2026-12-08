import { useEffect } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { usePopover } from '../../hooks/usePopover';
import { Icon } from '../ui/index.js';
import { PostLinks } from './PostMenu';
import { useUnread } from '../../utils/unread';

// Phones only (hidden from 640px up): Home, Browse, a raised Post button, Inbox and You.
export default function TabBar() {
  const { user, token } = useAuth();
  const unread = useUnread(token);
  const { pathname } = useLocation();
  const { open, setOpen, close, box, trigger } = usePopover();

  useEffect(() => {
    close();
  }, [pathname, close]);

  const tab = (to, icon, label, end = false) => (
    <NavLink to={to} end={end} className="ix-tab">
      <Icon name={icon} size={24} />
      <span>{label}</span>
    </NavLink>
  );

  return (
    <div className="ix-tabbar-wrap" ref={box}>
      {open && <div className="ix-menu ix-menu-sheet" role="group" aria-label="Post"><PostLinks onNavigate={close} /></div>}
      <nav className="ix-tabbar" aria-label="Main">
        {tab('/', 'home', 'Home', true)}
        {tab('/listings', 'grid', 'Browse')}
        <button ref={trigger} type="button" className="ix-tab ix-tab-post" aria-expanded={open} aria-haspopup="true" aria-label="Post" onClick={() => setOpen((v) => !v)}>
          <span className="ix-tab-plus"><Icon name="plus" size={24} /></span>
        </button>
        {tab('/inbox', 'inbox', unread > 0 ? `Inbox (${unread})` : 'Inbox')}
        {user ? tab('/profile', 'user', 'You') : tab('/login', 'user', 'You')}
      </nav>
    </div>
  );
}
