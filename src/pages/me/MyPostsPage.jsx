import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import ConfirmDialog from '../../components/ConfirmDialog';
import RequestCard from '../../components/RequestCard';
import { InlineError } from '../../components/Section';
import { Field, Flash, FormError } from '../../components/Ui';
import { Button, EmptyState, FilterChip, Icon, ListingCard } from '../../components/ui/index.js';
import { useAuth } from '../../context/AuthContext';
import { useForm } from '../../hooks/useForm';
import { useLoad } from '../../hooks/useLoad';
import { api, toFailure } from '../../services/api';
import { NEED_STATUSES, OWNER_REMOVAL_REASONS, formatPrice, labelOf } from '../../utils/labels';
import { cardProps } from '../../utils/listingView';
import { failureCopy } from '../../utils/messages';
import { validatePriceEdit } from '../../utils/validate';

const FILTERS = [
  { id: 'all', label: 'All', match: () => true },
  { id: 'active', label: 'Active', match: (item) => item.status === 'ACTIVE' },
  { id: 'out', label: 'Rented or lent out', match: (item) => item.status === 'RENTED' },
  { id: 'closed', label: 'Closed', match: (item) => !['ACTIVE', 'RENTED'].includes(item.status) },
];

const NEED_REASONS = [
  { value: 'OWNER_SOLD', choice: 'I found it' },
  { value: 'OWNER_UNAVAILABLE', choice: 'I no longer need it' },
  { value: 'OWNER_MISTAKE', choice: 'Posted by mistake' },
  { value: 'OWNER_DELETED', choice: 'Another reason' },
];

/** Deleting asks why first, so the reason is kept (and shows up in the admin's Removed tab). */
function DeleteDialog({ item, noun, busy, onConfirm, onCancel }) {
  const [reason, setReason] = useState('');
  const options = noun === 'request' ? NEED_REASONS : OWNER_REMOVAL_REASONS;
  return (
    <ConfirmDialog
      title={`Delete “${item.title}”?`}
      body={`${noun === 'request' ? 'It stops showing to other trainees.' : 'Everyone with an open enquiry will be told it was removed and their chat ends.'} This cannot be undone.`}
      confirmLabel={`Delete ${noun}`}
      tone="danger"
      busy={busy}
      disabled={!reason}
      onConfirm={() => onConfirm(reason)}
      onCancel={onCancel}
    >
      <fieldset className="me-reasons">
        <legend>Why are you deleting it?</legend>
        {options.map((option) => (
          <label key={option.value}>
            <input type="radio" name="reason" checked={reason === option.value} onChange={() => setReason(option.value)} />
            {option.choice}
          </label>
        ))}
      </fieldset>
    </ConfirmDialog>
  );
}

/** The price is the one thing that can change after posting. */
function PriceDialog({ item, token, onDone, onCancel }) {
  const form = useForm({ price: String(item.price) }, validatePriceEdit, ['price']);
  const save = () => form.handleSubmit(async (values) => {
    const price = Number(values.price);
    await api.updatePrice(item.id, price, token);
    onDone(`Price updated to ${formatPrice(price, item.price_unit)}.`);
  })({ preventDefault() {}, currentTarget: null });
  return (
    <ConfirmDialog title={`Change the price of “${item.title}”`} confirmLabel="Save price" busy={form.busy} onConfirm={save} onCancel={onCancel}>
      <Field label="New price (₹)" error={form.error('price')} hint="People already chatting with you will be told.">
        <input {...form.bind('price')} inputMode="numeric" />
      </Field>
      <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
    </ConfirmDialog>
  );
}

export default function MyPostsPage() {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const requests = pathname === '/me/requests';
  const { token, user } = useAuth();
  const listings = useLoad(() => api.myListings(token), [token]);
  const needs = useLoad(() => api.myNeeds(token), [token]);
  const received = useLoad(() => api.received(token), [token]);
  const [filter, setFilter] = useState('all');
  const [dialog, setDialog] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const load = requests ? needs : listings;
  const items = load.data;
  const shown = requests ? items : items?.filter(FILTERS.find((f) => f.id === filter).match);
  const enquiries = (id) => (received.data ? received.data.filter((i) => i.listing_id === id).length : null);

  const run = async (call, done) => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await call();
      await load.reload();
      setNotice(done);
    } catch (e) {
      setError(failureCopy(toFailure(e), 'generic').text);
    } finally {
      setBusy(false);
      setDialog(null);
    }
  };

  return (
    <main className="me-posts">
      <Link to="/me" className="me-up"><Icon name="left" size={16} />Profile</Link>
      <div className="br-head">
        <h1>Your posts</h1>
        <div className="me-switch" role="group" aria-label="Kind of post">
          <button type="button" aria-pressed={!requests} onClick={() => navigate('/me/listings')}>Listings{listings.data ? ` · ${listings.data.length}` : ''}</button>
          <button type="button" aria-pressed={requests} onClick={() => navigate('/me/requests')}>Requests{needs.data ? ` · ${needs.data.length}` : ''}</button>
        </div>
      </div>

      {!requests && (
        <div className="me-filters" role="group" aria-label="Status">
          {FILTERS.map((f) => <FilterChip key={f.id} selected={filter === f.id} onClick={() => setFilter(f.id)}>{f.label}</FilterChip>)}
        </div>
      )}

      <Flash />
      {notice && <p role="status" className="flash">{notice}</p>}
      {error && <p role="alert" className="error">{error}</p>}
      {load.status === 'failed' && <InlineError error={load.error} context={requests ? 'needs' : 'generic'} onRetry={load.reload} />}
      {load.status === 'loading' && !items && <p className="me-muted">Loading…</p>}

      {shown?.length > 0 && (
        <div className={requests ? 'rq-grid' : 'br-grid'}>
          {shown.map((item) => (requests ? (
            <div className="me-post" key={item.id}>
              <RequestCard need={{ ...item, user_id: user.id }} onOffer={() => {}} />
              <div className="me-actions">
                {item.status !== 'ACTIVE' && <span className="me-muted">{labelOf(NEED_STATUSES, item.status)}</span>}
                <button type="button" className="is-danger" disabled={busy} onClick={() => setDialog({ kind: 'delete', item })}>Delete</button>
              </div>
            </div>
          ) : (
            <div className="me-post" key={item.id}>
              <ListingCard {...cardProps(item)} />
              <div className="me-actions">
                {item.status === 'ACTIVE' && ['SELL', 'RENT'].includes(item.listing_type) && (
                  <button type="button" disabled={busy} onClick={() => setDialog({ kind: 'price', item })}>Edit price</button>
                )}
                {item.status === 'RENTED' && <button type="button" disabled={busy} onClick={() => setDialog({ kind: 'returned', item })}><Icon name="repeat" size={16} />Mark returned</button>}
                <Link to="/inbox">Enquiries{enquiries(item.id) === null ? '' : ` · ${enquiries(item.id)}`}</Link>
                <button type="button" className="is-danger" disabled={busy} onClick={() => setDialog({ kind: 'delete', item })}>Delete</button>
              </div>
            </div>
          )))}
        </div>
      )}

      {items && !items.length && (
        <div className="br-empty">
          <EmptyState
            icon={requests ? 'megaphone' : 'tag'}
            title={requests ? 'You have not asked for anything yet' : 'You have not posted anything yet'}
            action={<Button to={requests ? '/needs/new' : '/listings/new'}>{requests ? 'Post a request' : 'Post a listing'}</Button>}
          />
        </div>
      )}
      {items?.length > 0 && !shown.length && <p className="me-muted">Nothing here with that status.</p>}

      {dialog?.kind === 'delete' && (
        <DeleteDialog
          item={dialog.item}
          noun={requests ? 'request' : 'listing'}
          busy={busy}
          onCancel={() => setDialog(null)}
          onConfirm={(reason) => run(
            () => (requests ? api.deleteNeed(dialog.item.id, token, reason) : api.deleteListing(dialog.item.id, token, reason)),
            `“${dialog.item.title}” was deleted.`
          )}
        />
      )}
      {dialog?.kind === 'price' && (
        <PriceDialog item={dialog.item} token={token} onCancel={() => setDialog(null)} onDone={async (message) => { setDialog(null); await load.reload(); setNotice(message); }} />
      )}
      {dialog?.kind === 'returned' && (
        <ConfirmDialog
          title="Mark as returned?"
          body={`“${dialog.item.title}” will be available again.`}
          confirmLabel="Mark returned"
          busy={busy}
          onCancel={() => setDialog(null)}
          onConfirm={() => run(() => api.markReturned(dialog.item.id, token), `“${dialog.item.title}” is available again.`)}
        />
      )}
    </main>
  );
}
