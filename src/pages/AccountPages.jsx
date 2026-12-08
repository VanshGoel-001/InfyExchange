import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ChevronDown, Inbox, Megaphone, Package, Pencil, Send } from 'lucide-react';
import { AccountLayout } from '../components/Layout';
import PhoneAccount from '../components/shell/PhoneAccount';
import { Avatar, Banner, Field, Flash, FormError, Pill } from '../components/Ui';
import { api, safe, toFailure } from '../services/api';
import { InlineError, SectionBoundary } from '../components/Section';
import { useLoad } from '../hooks/useLoad';
import { failureCopy } from '../utils/messages';
import { useAuth } from '../context/AuthContext';
import { useForm } from '../hooks/useForm';
import { NeedCard, ProductCard } from '../components/Cards';
import { SkeletonCard } from '../components/ErrorBoundary';
import {
  DECLINE_REPLIES,
  INTEREST_STATUSES,
  LISTING_STATUSES,
  OWNER_REMOVAL_REASONS,
  ROLES,
  formatDate,
  formatPrice,
  hasChat,
  labelOf,
  toneOf,
} from '../utils/labels';
import { todayISO, validatePriceEdit, validateProfileEdit } from '../utils/validate';
import { DataCard, EmailCard, PasswordCard, PhoneRow, PhotoControl } from './ProfileSettings';

function EditProfileForm({ user, token, onDone }) {
  const { setUser } = useAuth();
  const form = useForm({ role: user.role || '', joining_date: user.joining_date || '' }, validateProfileEdit, ['role', 'joining_date']);
  const { bind, error } = form;

  const save = form.handleSubmit(async (values) => {
    const updated = await api.updateProfile({ role: values.role, joining_date: values.joining_date }, token);
    setUser(updated);
    onDone('Your profile has been updated.');
  });

  return (
    <form className="edit-profile" onSubmit={save} noValidate>
      <Field label="Your role" required error={error('role')}>
        <select {...bind('role')}>
          <option value="" disabled>Choose your role</option>
          {ROLES.map((role) => (
            <option key={role.value} value={role.value}>{role.option}</option>
          ))}
        </select>
      </Field>
      <Field label="Date you joined Infosys" required error={error('joining_date')}>
        <input {...bind('joining_date')} type="date" max={todayISO()} />
      </Field>
      <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
      <div className="button-row">
        <button className="primary" disabled={form.busy} aria-busy={form.busy}>{form.busy ? 'Saving…' : 'Save changes'}</button>
        <button type="button" className="outline" onClick={() => onDone('')} disabled={form.busy}>Cancel</button>
      </div>
    </form>
  );
}

export function ProfilePage() {
  const { token, user } = useAuth();
  const summaryLoad = useLoad(() => api.summary(token), [token]);
  const summary = summaryLoad.data;
  const [editing, setEditing] = useState(false);
  const [saved, setSaved] = useState('');

  const stats = [
    [Package, summary?.my_listings_count, 'Listings I posted', '/my-listings'],
    [Megaphone, summary?.my_needs_count, 'Needs I posted', '/my-needs'],
    [Send, summary?.my_interests_count, 'Enquiries I sent', '/activity'],
    [Inbox, summary?.requests_received_count, 'Enquiries I received', '/activity', summary?.pending_requests_received_count],
  ];

  return (
    <AccountLayout>
      <PhoneAccount />
      <Banner title="My profile" subtitle="Your details and a quick look at what you have going on." />
      <Flash />

      <div className="dashboard-grid profile-dashboard">
        <section>
          <div className="panel personal">
            <h2>
              Your details
              {!editing && (
                <button type="button" className="link-button" onClick={() => { setSaved(''); setEditing(true); }}>
                  <Pencil aria-hidden="true" /> Edit
                </button>
              )}
            </h2>
            {saved && <p role="status" className="flash">{saved}</p>}
            <div className="personal-content">
              <PhotoControl />
              {editing ? (
                <EditProfileForm
                  user={user}
                  token={token}
                  onDone={(message) => {
                    setSaved(message);
                    setEditing(false);
                  }}
                />
              ) : (
                <>
                  <div>
                    <small>Name</small>
                    <p>{user.name}</p>
                    <small>Email</small>
                    <p>{user.email}</p>
                    <PhoneRow />
                  </div>
                  <div>
                    <small>Role</small>
                    <p>{labelOf(ROLES, user.role) || 'Not added yet'}</p>
                    <small>Joined Infosys</small>
                    <p>{user.joining_date ? formatDate(user.joining_date) : 'Not added yet'}</p>
                  </div>
                </>
              )}
            </div>
            {!editing && <p className="form-lead">Edit changes your role and joining date. Your name and email are fixed.</p>}
          </div>
          <EmailCard />
          <PasswordCard />
          <DataCard />
        </section>

        <section>
          <div className="panel summary">
            <h2>At a glance</h2>
            <div>
              {stats.map(([Icon, count, name, to, waiting]) => (
                <Link className="stat" to={to} key={name}>
                  <Icon aria-hidden="true" />
                  <b>
                    {summary ? count : '—'}
                    <small>{name}</small>
                    {waiting > 0 && <small className="waiting">{waiting} waiting for your reply</small>}
                  </b>
                </Link>
              ))}
            </div>
            {summaryLoad.status === 'failed' && !summary && <InlineError error={summaryLoad.error} context="stat" onRetry={summaryLoad.reload} />}
          </div>

          <div className="panel quick">
            <h2>Quick actions</h2>
            <Link className="outline" to="/listings/new">Post a listing</Link>
            <Link className="outline" to="/needs/new">Post a need</Link>
            <Link className="outline" to="/activity">Enquiries</Link>
          </div>
        </section>
      </div>
    </AccountLayout>
  );
}

export function ActivityPage() {
  const { token } = useAuth();
  // null until both lists have really arrived.
  const [data, setData] = useState(null);
  const [failure, setFailure] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(null);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    const [sent, received] = await Promise.all([safe(api.sent(token)), safe(api.received(token))]);
    setLoading(false);
    if (sent.aborted || received.aborted) return;
    if (!sent.ok || !received.ok) {
      setFailure((sent.ok ? received : sent).error);
      return;
    }
    setFailure(null);
    setData({ sent: sent.data, received: received.data });
  };

  useEffect(() => {
    if (token) load();
  }, [token]);

  const respond = async (item, action, reply) => {
    if (
      action === 'accept' &&
      !window.confirm(`Accept ${item.interested_user_name}'s enquiry? A chat opens, and you will both be able to see each other's phone and email.`)
    ) {
      return;
    }
    setBusy(item.id);
    setError('');
    setNotice('');
    try {
      if (action === 'accept') await api.accept(item.id, token);
      else await api.reject(item.id, token, reply);
      setNotice(action === 'accept' ? 'Enquiry accepted. You can chat now.' : 'Enquiry declined.');
      load();
    } catch (e) {
      setError(failureCopy(toFailure(e), 'generic').text);
    } finally {
      setBusy(null);
    }
  };

  return (
    <AccountLayout>
      <Banner
        title="Enquiries"
        subtitle="People who asked about your listings, and the listings you asked about."
        kind="activity"
      />
      {error && <p role="alert" className="error">{error}</p>}
      {notice && <p role="status" className="flash">{notice}</p>}
      {failure && <InlineError error={failure} context="generic" onRetry={load} />}

      <div className="lower-tables">
        <SectionBoundary name="received enquiries" context="generic">
          <Requests items={data ? data.received : null} loading={loading} onRespond={respond} busy={busy} token={token} />
        </SectionBoundary>
        <SectionBoundary name="sent enquiries" context="generic">
          <SentRequests items={data ? data.sent : null} loading={loading} token={token} />
        </SectionBoundary>
        <SectionBoundary name="offers" context="generic">
          <Offers token={token} />
        </SectionBoundary>
      </div>
    </AccountLayout>
  );
}

export function MyListingsPage() {
  const { token } = useAuth();
  // null until the list has really arrived; an empty list is a real answer, a failure is not.
  const [items, setItems] = useState(null);
  const [failure, setFailure] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [editing, setEditing] = useState(null);
  const [removing, setRemoving] = useState(null);
  const [busy, setBusy] = useState(null);
  const [loading, setLoading] = useState(true);

  // Returns the promise so a caller can show its notice only once the list is up to date.
  const load = async () => {
    setLoading(true);
    const result = await safe(api.myListings(token));
    setLoading(false);
    if (result.aborted) return;
    if (result.ok) {
      setItems(result.data);
      setFailure(null);
    } else {
      setFailure(result.error);
    }
  };

  useEffect(() => {
    if (token) load();
  }, [token]);

  const remove = async (item, reason) => {
    setBusy(item.id);
    setError('');
    setNotice('');
    try {
      await api.deleteListing(item.id, token, reason);
      setRemoving(null);
      load();
    } catch (e) {
      setError(failureCopy(toFailure(e), 'generic').text);
    } finally {
      setBusy(null);
    }
  };

  const markReturned = async (item) => {
    if (!window.confirm(`Mark “${item.title}” as returned? It will be available again.`)) return;
    setBusy(item.id);
    setError('');
    setNotice('');
    try {
      await api.markReturned(item.id, token);
      await load();
      setNotice(`“${item.title}” is available again.`);
    } catch (e) {
      setError(failureCopy(toFailure(e), 'generic').text);
    } finally {
      setBusy(null);
    }
  };

  return (
    <AccountLayout>
      <Banner title="My listings" subtitle="Everything you have posted for the community." />
      <Flash />
      <div className="personal-page-head">
        <p>{items ? `${items.length} ${items.length === 1 ? 'listing' : 'listings'}` : loading ? 'Loading…' : '—'}</p>
        <Link className="primary" to="/listings/new">Post a listing</Link>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {failure && <InlineError error={failure} context="generic" onRetry={load} />}
      {notice && <p role="status" className="flash">{notice}</p>}

      {items === null && loading ? (
        <div className="my-items-grid">
          {[...Array(3)].map((_, i) => (
            <SkeletonCard key={i} />
          ))}
        </div>
      ) : items && (
        <section className="my-items-grid">
          {items.map((item, index) => (
            <article className="my-item" key={item.id}>
              <ProductCard item={item} i={index} />
              <div className="my-item-status">
                <Pill tone={toneOf(LISTING_STATUSES, item.status)}>{labelOf(LISTING_STATUSES, item.status)}</Pill>
              </div>
              {editing === item.id && (
                <PriceEditor
                  item={item}
                  token={token}
                  onDone={async (message) => {
                    setEditing(null);
                    if (message) await load();
                    setNotice(message);
                  }}
                />
              )}
              {removing === item.id && (
                <RemovePanel item={item} busy={busy === item.id} onConfirm={(reason) => remove(item, reason)} onCancel={() => setRemoving(null)} />
              )}
              <div className="my-item-actions">
                <Link className="outline" to={`/listings/${item.id}`}>View</Link>
                {item.status === 'ACTIVE' && ['SELL', 'RENT'].includes(item.listing_type) && editing !== item.id && (
                  <button className="outline" onClick={() => { setNotice(''); setEditing(item.id); }}>Edit price</button>
                )}
                {item.status === 'RENTED' && (
                  <button className="outline" disabled={busy === item.id} onClick={() => markReturned(item)}>Mark returned</button>
                )}
                <button className="danger" disabled={busy === item.id || removing === item.id} onClick={() => { setNotice(''); setEditing(null); setRemoving(item.id); }}>
                  Delete
                </button>
              </div>
            </article>
          ))}
        </section>
      )}

      {items && !loading && !items.length && !failure && (
        <section className="panel empty-state">
          <h2>You have not posted anything yet</h2>
          <p>Post a listing and other trainees can find it.</p>
          <Link className="primary" to="/listings/new">Post a listing</Link>
        </section>
      )}
    </AccountLayout>
  );
}

/** Deleting asks why first, so the reason is kept (and shows up in the admin's Removed tab). One tap, then confirm. */
const NEED_REASONS = [
  { value: 'OWNER_SOLD', choice: 'I found it' },
  { value: 'OWNER_UNAVAILABLE', choice: 'I no longer need it' },
  { value: 'OWNER_MISTAKE', choice: 'Posted by mistake' },
  { value: 'OWNER_DELETED', choice: 'Another reason' },
];

function RemovePanel({ item, busy, onConfirm, onCancel, noun = 'listing' }) {
  const [reason, setReason] = useState('');
  const options = noun === 'need' ? NEED_REASONS : OWNER_REMOVAL_REASONS;

  return (
    <div className="remove-panel" role="group" aria-label={`Delete ${item.title}`}>
      <b>Why are you deleting it?</b>
      <div className="remove-reasons">
        {options.map((option) => (
          <label key={option.value}>
            <input type="radio" name={`remove-${noun}-${item.id}`} checked={reason === option.value} onChange={() => setReason(option.value)} disabled={busy} />
            {option.choice}
          </label>
        ))}
      </div>
      <small>
        {noun === 'need' ? 'It stops showing to other trainees.' : 'Everyone with an open enquiry will be told it was removed and their chat ends.'} This cannot be undone.
      </small>
      <div className="button-row">
        <button type="button" className="danger compact" disabled={!reason || busy} onClick={() => onConfirm(reason)}>
          {busy ? 'Deleting…' : `Delete ${noun}`}
        </button>
        <button type="button" className="outline compact" onClick={onCancel} disabled={busy}>Cancel</button>
      </div>
    </div>
  );
}

/** The price is the one thing that can change after posting. */
function PriceEditor({ item, token, onDone }) {
  const form = useForm({ price: String(item.price) }, validatePriceEdit, ['price']);

  const save = form.handleSubmit(async (values) => {
    const price = Number(values.price);
    await api.updatePrice(item.id, price, token);
    onDone(`Price updated to ${formatPrice(price, item.price_unit)}.`);
  });

  return (
    <form className="price-editor" onSubmit={save} noValidate>
      <Field label="New price (₹)" error={form.error('price')} hint="People already chatting with you will be told.">
        <input {...form.bind('price')} inputMode="numeric" />
      </Field>
      <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
      <div className="button-row">
        <button className="primary compact" disabled={form.busy}>{form.busy ? 'Saving…' : 'Save price'}</button>
        <button type="button" className="outline compact" onClick={() => onDone('')} disabled={form.busy}>Cancel</button>
      </div>
    </form>
  );
}

export function MyNeedsPage() {
  const { token } = useAuth();
  const needsLoad = useLoad(() => api.myNeeds(token), [token]);
  const items = needsLoad.data;
  const loading = needsLoad.status === 'loading';
  const [removing, setRemoving] = useState(null);
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const remove = async (item, reason) => {
    setBusy(item.id);
    setError('');
    setNotice('');
    try {
      await api.deleteNeed(item.id, token, reason);
      setRemoving(null);
      setNotice(`“${item.title}” was deleted.`);
      await needsLoad.reload();
    } catch (e) {
      setError(failureCopy(toFailure(e), 'generic').text);
    } finally {
      setBusy(null);
    }
  };

  return (
    <AccountLayout>
      <Banner title="My needs" subtitle="Things you have asked the community for." kind="need" />
      <Flash />
      <div className="personal-page-head">
        <p>{items ? `${items.length} ${items.length === 1 ? 'need' : 'needs'}` : loading ? 'Loading…' : '—'}</p>
        <Link className="primary" to="/needs/new">Post a need</Link>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {notice && <p role="status" className="flash">{notice}</p>}
      {needsLoad.status === 'failed' && <InlineError error={needsLoad.error} context="needs" onRetry={needsLoad.reload} />}

      <section className="my-items-grid my-needs-grid">
        {items?.map((item, index) => (
          <article className="my-item" key={item.id}>
            <NeedCard item={item} i={index} />
            {removing === item.id && (
              <RemovePanel noun="need" item={item} busy={busy === item.id} onConfirm={(reason) => remove(item, reason)} onCancel={() => setRemoving(null)} />
            )}
            <div className="my-item-actions">
              <button className="danger" disabled={busy === item.id || removing === item.id} onClick={() => { setNotice(''); setRemoving(item.id); }}>Delete</button>
            </div>
          </article>
        ))}
      </section>

      {items && !items.length && (
        <section className="panel empty-state">
          <h2>You have not asked for anything yet</h2>
          <p>Post a need and let the community know what you are looking for.</p>
          <Link className="primary" to="/needs/new">Post a need</Link>
        </section>
      )}
    </AccountLayout>
  );
}

function Requests({ items, loading, onRespond, busy, token }) {
  return (
    <section className="panel request-panel">
      <h2>
        Enquiries about my listings <small>({items ? items.length : '—'})</small>
      </h2>
      {items?.map((item) => (
        <div className="request" key={item.id}>
          <div className="request-main">
            <b><Avatar src={item.interested_user_avatar_url} name={item.interested_user_name} className="avatar tiny" /> {item.interested_user_name}{item.interested_user_role && <small> · {labelOf(ROLES, item.interested_user_role)}</small>}</b>
            <Link to={`/listings/${item.listing_id}`}>{item.listing_title}</Link>
            <p>{item.message ? `“${item.message}”` : 'No message'}</p>
            <small>{formatDate(item.created_at)}</small>
          </div>
          <div className="request-side">
            <Pill tone={toneOf(INTEREST_STATUSES, item.status)}>{labelOf(INTEREST_STATUSES, item.status)}</Pill>
            {item.status === 'PENDING' && (
              <div className="button-row">
                <button className="primary compact" disabled={busy === item.id} onClick={() => onRespond(item, 'accept')}>
                  Accept
                </button>
                <DeclineButton busy={busy === item.id} onDecline={(reply) => onRespond(item, 'reject', reply)} />
              </div>
            )}
            {hasChat(item) && <ChatLink item={item} />}
            {hasChat(item) && <ContactReveal interestId={item.id} token={token} />}
          </div>
        </div>
      ))}
      {items && !loading && !items.length && <p className="empty">No one has enquired about your listings yet.</p>}
    </section>
  );
}

/** Offers: people who offered an item for my needs (accept or decline), and offers I made. */
function Offers({ token }) {
  const received = useLoad(() => api.offersReceived(token), [token]);
  const sent = useLoad(() => api.offersSent(token), [token]);
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState('');

  const answer = async (offer, accept) => {
    setBusy(offer.id);
    setError('');
    try {
      await (accept ? api.acceptOffer(offer.id, token) : api.declineOffer(offer.id, token));
      await received.reload();
    } catch (e) {
      setError(failureCopy(toFailure(e), 'generic').text);
    } finally {
      setBusy(null);
    }
  };

  const nothing = !(received.data?.length || sent.data?.length);
  if (nothing && received.status !== 'failed' && sent.status !== 'failed') return null;

  return (
    <section className="panel request-panel offers-panel">
      <h2>Offers <small>({(received.data?.length ?? 0) + (sent.data?.length ?? 0)})</small></h2>
      {error && <p role="alert" className="error">{error}</p>}
      {received.status === 'failed' && !received.data && <InlineError error={received.error} context="generic" onRetry={received.reload} />}
      {received.data?.map((offer) => (
        <div className="request" key={`r${offer.id}`}>
          <div className="request-main">
            <b><Avatar src={offer.offerer_avatar_url} name={offer.offerer_name} className="avatar tiny" /> {offer.offerer_name} offered “{offer.listing_title}”</b>
            <p>For your need “{offer.need_title}” · {formatPrice(offer.listing_price, offer.listing_price_unit)}</p>
            {offer.message && <p>“{offer.message}”</p>}
            <small>{formatDate(offer.created_at)}</small>
          </div>
          <div className="request-side">
            <Pill tone={offer.status === 'ACCEPTED' ? 'status' : offer.status === 'DECLINED' ? 'pink' : 'pending'}>
              {offer.status === 'ACCEPTED' ? 'Accepted' : offer.status === 'DECLINED' ? 'Declined' : 'Waiting for you'}
            </Pill>
            {offer.status === 'PENDING' && (
              <div className="button-row">
                <button className="primary compact" disabled={busy === offer.id} onClick={() => answer(offer, true)}>Accept</button>
                <button className="outline compact" disabled={busy === offer.id} onClick={() => answer(offer, false)}>Decline</button>
              </div>
            )}
            {offer.interest_id && <Link className="outline compact" to={`/chats/${offer.interest_id}`}>Open chat</Link>}
          </div>
        </div>
      ))}
      {sent.data?.map((offer) => (
        <div className="request" key={`s${offer.id}`}>
          <div className="request-main">
            <b>You offered “{offer.listing_title}” to {offer.need_owner_name}</b>
            <p>For “{offer.need_title}”</p>
            <small>{formatDate(offer.created_at)}</small>
          </div>
          <div className="request-side">
            <Pill tone={offer.status === 'ACCEPTED' ? 'status' : offer.status === 'DECLINED' ? 'pink' : 'pending'}>
              {offer.status === 'ACCEPTED' ? 'Accepted' : offer.status === 'DECLINED' ? 'Declined' : 'Waiting'}
            </Pill>
            {offer.interest_id && <Link className="outline compact" to={`/chats/${offer.interest_id}`}>Open chat</Link>}
          </div>
        </div>
      ))}
    </section>
  );
}

function SentRequests({ items, loading, token }) {
  return (
    <section className="panel request-panel">
      <h2>
        Listings I asked about <small>({items ? items.length : '—'})</small>
      </h2>
      {items?.map((item) => (
        <div className="request" key={item.id}>
          <div className="request-main">
            <b>
              <Link to={`/listings/${item.listing_id}`}>{item.listing_title}</Link>
            </b>
            <p>{item.message ? `“${item.message}”` : 'No message'}</p>
            {item.decline_reply && <p>They said: “{item.decline_reply}”</p>}
            <small>{formatDate(item.created_at)}</small>
          </div>
          <div className="request-side">
            <Pill tone={toneOf(INTEREST_STATUSES, item.status)}>{labelOf(INTEREST_STATUSES, item.status)}</Pill>
            {hasChat(item) && <ChatLink item={item} />}
            {hasChat(item) && <ContactReveal interestId={item.id} token={token} />}
          </div>
        </div>
      ))}
      {items && !loading && !items.length && (
        <p className="empty">
          You have not enquired about any listings yet. <Link to="/listings">Browse listings</Link>
        </p>
      )}
    </section>
  );
}

/** Opens the chat for an enquiry; the badge counts messages from the other person you have not read. */
function ChatLink({ item }) {
  return (
    <Link className="outline compact" to={`/chats/${item.id}`}>
      Open chat
      {item.unread_count > 0 && (
        <span className="badge" aria-label={`${item.unread_count} unread`}>
          {item.unread_count}
        </span>
      )}
    </Link>
  );
}

/** One tap declines. The arrow beside it offers quick replies that are sent along with the decline. */
function DeclineButton({ busy, onDecline }) {
  const [open, setOpen] = useState(false);
  return (
    <span className="decline-split">
      <button className="danger compact" disabled={busy} onClick={() => onDecline()}>
        Decline
      </button>
      <button
        className="danger compact caret"
        disabled={busy}
        aria-label="Decline with a reply"
        aria-expanded={open}
        onClick={() => setOpen((current) => !current)}
      >
        <ChevronDown aria-hidden="true" />
      </button>
      {open && (
        <span className="decline-menu">
          {DECLINE_REPLIES.map((reply) => (
            <button
              key={reply}
              onClick={() => {
                setOpen(false);
                onDecline(reply);
              }}
            >
              {reply}
            </button>
          ))}
        </span>
      )}
    </span>
  );
}

/**
 * Reveals the other person's contact details once the enquiry is accepted.
 * Nothing is fetched until the click, so details are not loaded for every row.
 * The server still checks that the request is accepted and that you are one of the two people.
 */
export function ContactReveal({ interestId, token }) {
  const [state, setState] = useState('idle'); // idle | loading | revealed | error
  const [contact, setContact] = useState(null);
  const [error, setError] = useState('');

  const reveal = async () => {
    setState('loading');
    setError('');
    try {
      setContact(await api.contact(interestId, token));
      setState('revealed');
    } catch (e) {
      setError(failureCopy(toFailure(e), 'generic').text);
      setState('error');
    }
  };

  if (state === 'revealed' && contact) {
    return (
      <span className="contact-card">
        <b>{contact.name}</b>
        <a href={`mailto:${contact.email}`}>{contact.email}</a>
        <a href={`tel:${contact.phone}`}>{contact.phone}</a>
      </span>
    );
  }

  return (
    <span className="contact-reveal">
      <button className="outline compact" disabled={state === 'loading'} onClick={reveal}>
        {state === 'loading' ? 'Loading…' : 'Show contact details'}
      </button>
      {state === 'error' && <small className="field-error" role="alert">{error}</small>}
    </span>
  );
}
