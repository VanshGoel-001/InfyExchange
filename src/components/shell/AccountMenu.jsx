import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { usePopover } from '../../hooks/usePopover';
import { Icon } from '../ui/index.js';

export const initialsOf = (name) => {
  const parts = String(name || '?').trim().split(/\s+/);
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase();
};

export function UserAvatar({ user }) {
  return user.avatar_url
    ? <img className="ix-avatar" src={user.avatar_url} alt="" />
    : <span className="ix-avatar" aria-hidden="true">{initialsOf(user.name)}</span>;
}

// Desktop and tablet: the avatar opens the account links. Esc and a click outside close it.
export default function AccountMenu() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { open, setOpen, close, box, trigger } = usePopover();

  const leave = () => {
    close();
    logout();
    navigate('/');
  };

  return (
    <div className="ix-menu-wrap" ref={box}>
      {/* The visible initials start the name, so "click SS" works for speech users (WCAG 2.5.3 label in name). */}
      <button ref={trigger} type="button" className="ix-avatar-btn" aria-label={`${user.avatar_url ? '' : `${initialsOf(user.name)}, `}Account menu for ${user.name}`} aria-expanded={open} aria-haspopup="true" onClick={() => setOpen((v) => !v)}>
        <UserAvatar user={user} />
      </button>
      {open && (
        <div className="ix-menu" role="group" aria-label="Account">
          <div className="ix-menu-head"><b>{user.name}</b></div>
          <Link to="/me" onClick={close}><Icon name="user" />Profile</Link>
          <Link to="/me/listings" onClick={close}><Icon name="list" />My listings</Link>
          <Link to="/me/requests" onClick={close}><Icon name="megaphone" />My requests</Link>
          <Link to="/inbox" onClick={close}><Icon name="inbox" />Inbox</Link>
          {user.is_admin && <Link to="/admin" onClick={close}><Icon name="admin" />Admin</Link>}
          <button type="button" onClick={leave}><Icon name="logout" />Log out</button>
        </div>
      )}
    </div>
  );
}
