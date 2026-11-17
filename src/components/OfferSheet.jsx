import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { X } from 'lucide-react';
import { FormError } from './Ui';
import { InlineError } from './Section';
import { useAuth } from '../context/AuthContext';
import { useForm } from '../hooks/useForm';
import { useLoad } from '../hooks/useLoad';
import { api } from '../services/api';
import { formatPrice } from '../utils/labels';

/**
 * "I have this": offer one of your own listings to the person who posted a need. Opens as a panel (a bottom sheet
 * on a phone). If you have nothing listed yet it points to posting one. The offer shows no contact details; the
 * person who asked decides, and accepting opens a chat.
 */
export default function OfferSheet({ need, onClose, onDone }) {
  const { token } = useAuth();
  const mine = useLoad(() => api.myListings(token), [token]);
  const [listingId, setListingId] = useState('');
  const form = useForm({ message: '' }, (v) => (v.message.length > 300 ? { message: 'Keep it under 300 characters.' } : {}), ['message']);

  useEffect(() => {
    const onKey = (event) => event.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = '';
    };
  }, [onClose]);

  const active = (mine.data ?? []).filter((item) => item.status === 'ACTIVE');

  const send = form.handleSubmit(async (values) => {
    if (!listingId) throw Object.assign(new Error('Choose which item you are offering.'), { name: 'ApiError', status: 422, kind: 'invalid', fields: {} });
    await api.offerOnNeed(need.id, { listing_id: Number(listingId), message: values.message.trim() || undefined }, token);
    onDone();
  });

  return (
    <div className="picker-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div className="picker offer-sheet" role="dialog" aria-modal="true" aria-label="Offer an item">
        <div className="picker-head">
          <b>Offer something for “{need.title}”</b>
          <button type="button" className="picker-close" aria-label="Close" onClick={onClose}><X aria-hidden="true" /></button>
        </div>

        <form className="picker-body offer-body" onSubmit={send} noValidate>
          {mine.status === 'loading' && <p className="picker-empty">Loading your listings…</p>}
          {mine.status === 'failed' && !mine.data && <InlineError error={mine.error} context="listings" onRetry={mine.reload} />}

          {mine.data && !active.length && (
            <p className="picker-empty">
              You have nothing listed to offer yet. <Link to="/listings/new">Post a listing</Link> first, then come back.
            </p>
          )}

          {active.length > 0 && (
            <>
              <p className="picker-title">Which of your items?</p>
              <div className="offer-list" role="radiogroup" aria-label="Your items">
                {active.map((item) => (
                  <label key={item.id} className={`picker-row${String(item.id) === listingId ? ' chosen' : ''}`}>
                    <input type="radio" name="offer-listing" checked={String(item.id) === listingId} onChange={() => setListingId(String(item.id))} />
                    <span>
                      {item.title}
                      <small>{formatPrice(item.price, item.price_unit)}</small>
                    </span>
                  </label>
                ))}
              </div>
              <label className="offer-message">
                Say something, optional
                <textarea {...form.bind('message')} maxLength={300} rows={3} placeholder="e.g. Barely used, you can try it first." />
              </label>
              <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
              <p className="picker-note">They will see your name and the item. Your phone number and email are only shown once they accept.</p>
              <div className="button-row">
                <button className="primary" disabled={!listingId || form.busy} aria-busy={form.busy}>{form.busy ? 'Sending…' : 'Send offer'}</button>
                <button type="button" className="outline" onClick={onClose} disabled={form.busy}>Cancel</button>
              </div>
            </>
          )}
        </form>
      </div>
    </div>
  );
}
