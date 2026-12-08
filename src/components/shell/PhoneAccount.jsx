import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { Icon } from '../ui/index.js';

/** Phones have no account menu in the top bar: the "You" tab shows the same links here, including Log out. */
export default function PhoneAccount() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  if (!user) return null;
  return (
    <nav className="ix-account" aria-label="Account">
      <Link to="/my-listings"><Icon name="list" />My listings</Link>
      <Link to="/my-needs"><Icon name="megaphone" />My requests</Link>
      <Link to="/activity"><Icon name="inbox" />Enquiries</Link>
      {user.is_admin && <Link to="/admin"><Icon name="admin" />Admin</Link>}
      <button type="button" onClick={() => { logout(); navigate('/'); }}><Icon name="logout" />Log out</button>
    </nav>
  );
}
