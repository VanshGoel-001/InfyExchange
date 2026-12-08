import { Link, useNavigate, useParams } from 'react-router-dom';
import { InlineError, SectionBoundary } from '../../components/Section';
import { Field, Flash, FormError } from '../../components/Ui';
import { UserAvatar } from '../../components/shell/AccountMenu';
import { Button, Icon } from '../../components/ui/index.js';
import { useAuth } from '../../context/AuthContext';
import { useForm } from '../../hooks/useForm';
import { useLoad } from '../../hooks/useLoad';
import { api } from '../../services/api';
import { ROLES, labelOf, parseTime } from '../../utils/labels';
import { todayISO, validateProfileEdit } from '../../utils/validate';
import { DataCard, DigestCard, EmailCard, PasswordCard, PhoneRow, PhotoControl } from '../ProfileSettings';
import { useState } from 'react';

const SECTIONS = [
  { id: 'profile', label: 'Profile', phoneLabel: 'Edit profile', icon: 'user' },
  { id: 'account', label: 'Account and security', icon: 'lock' },
  { id: 'notifications', label: 'Notifications', icon: 'bell' },
  { id: 'data', label: 'Your data', icon: 'alert' },
];

function AboutCard() {
  const { token, user, setUser } = useAuth();
  const form = useForm({ role: user.role || '', joining_date: user.joining_date || '' }, validateProfileEdit, ['role', 'joining_date']);
  const [saved, setSaved] = useState(false);

  const save = form.handleSubmit(async (values) => {
    setUser(await api.updateProfile({ role: values.role, joining_date: values.joining_date }, token));
    setSaved(true);
  });

  return (
    <form className="me-card" onSubmit={save} noValidate>
      <h2>About you</h2>
      <p>Your name and email are fixed. You can change your role and joining date.</p>
      <div className="po-group" role="radiogroup" aria-labelledby="me-role">
        <span className="field-label" id="me-role">Role</span>
        <div className="po-chips">
          {ROLES.map((role) => (
            <label key={role.value} className="po-chip" title={role.option}>
              <input type="radio" name="role" value={role.value} checked={form.values.role === role.value} onChange={() => { setSaved(false); form.set('role', role.value); }} />
              {role.label}
            </label>
          ))}
        </div>
        {form.error('role') && <small className="field-error" role="alert">{form.error('role')}</small>}
      </div>
      <Field label="Joining date" error={form.error('joining_date')}>
        <input {...form.bind('joining_date')} type="date" max={todayISO()} />
      </Field>
      <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
      {saved && <p role="status" className="flash">Your profile has been updated.</p>}
      <div><Button type="submit" loading={form.busy}>{form.busy ? 'Saving…' : 'Save changes'}</Button></div>
    </form>
  );
}

export default function SettingsPage() {
  const { section } = useParams();
  const navigate = useNavigate();
  const { token, user, logout } = useAuth();
  const summaryLoad = useLoad(() => api.summary(token), [token]);
  const summary = summaryLoad.data;
  const current = SECTIONS.find((s) => s.id === section) ?? SECTIONS[0];
  const since = parseTime(user.joining_date)?.toLocaleDateString('en-IN', { month: 'short', year: 'numeric' });
  const about = [labelOf(ROLES, user.role) || 'Trainee', since ? `joined ${since}` : null].filter(Boolean).join(' · ');
  const phone = user.phone ? `+91 ${user.phone.slice(0, 5)} ••• ${user.phone.slice(-2)}` : null;
  const waiting = summary?.pending_requests_received_count;

  // A number that has not arrived is a dash, never a zero.
  const tile = (to, count, label, extra) => (
    <Link to={to} className="me-tile">
      <b>{summary ? count : '—'}</b>
      <span>{label}</span>
      {extra > 0 && <em>{extra} waiting for you</em>}
    </Link>
  );

  const leave = () => {
    logout();
    navigate('/');
  };

  return (
    <main className={`me${section ? ' has-section' : ''}`}>
      <aside className="me-side">
        <div className="me-id">
          <UserAvatar user={user} />
          <div>
            <h2>{user.name}</h2>
            <p>{about}</p>
            {phone && <p className="me-phone">{phone}</p>}
          </div>
          {user.email_verified !== false && <span className="me-verified"><Icon name="shield" size={16} />Verified email</span>}
        </div>
        <div className="me-tiles">
          {tile('/me/listings', summary?.my_listings_count, 'My listings')}
          {tile('/me/requests', summary?.my_needs_count, 'My requests')}
          {tile('/inbox', summary?.my_interests_count, 'Enquiries sent')}
          {tile('/inbox', summary?.requests_received_count, 'Received', waiting)}
        </div>
        {summaryLoad.status === 'failed' && !summary && <InlineError error={summaryLoad.error} context="stat" onRetry={summaryLoad.reload} />}
        <nav className="me-nav" aria-label="Settings">
          {SECTIONS.map((s) => (
            <Link key={s.id} to={`/me/settings/${s.id}`} aria-current={current.id === s.id ? 'page' : undefined} className={s.id === 'data' ? 'is-danger' : ''}>
              <Icon name={s.icon} />
              <span className="me-desk">{s.label}</span>
              <span className="me-phone-only">{s.phoneLabel ?? s.label}</span>
              <Icon name="right" size={16} className="me-chev" />
            </Link>
          ))}
          <Link to="/night" className="me-night"><Icon name="moon" /><span>Night cravings</span><Icon name="right" size={16} className="me-chev" /></Link>
          {user.is_admin && <Link to="/admin" className="me-night"><Icon name="admin" /><span>Admin</span><Icon name="right" size={16} className="me-chev" /></Link>}
          <button type="button" onClick={leave}><Icon name="logout" />Log out</button>
        </nav>
      </aside>

      <section className="me-main">
        <Link to="/me" className="me-back"><Icon name="left" size={16} />You</Link>
        <h1>{current.label}</h1>
        <Flash />
        <SectionBoundary name={current.label} context="generic">
          {current.id === 'profile' && (
            <>
              <div className="me-card"><h2>Photo</h2><p>JPEG, PNG or WebP, up to 5 MB. Shown on your listings and in chat.</p><PhotoControl /></div>
              <AboutCard />
            </>
          )}
          {current.id === 'account' && (
            <>
              <EmailCard />
              <div className="me-card"><h2>Phone</h2><PhoneRow /></div>
              <PasswordCard />
            </>
          )}
          {current.id === 'notifications' && <DigestCard />}
          {current.id === 'data' && <DataCard />}
        </SectionBoundary>
      </section>
    </main>
  );
}
