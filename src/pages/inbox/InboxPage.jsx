import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { InlineError, SectionBoundary } from '../../components/Section';
import { initialsOf } from '../../components/shell/AccountMenu';
import { Button, EmptyState, TypeTabs } from '../../components/ui/index.js';
import { useAuth } from '../../context/AuthContext';
import { useLoad } from '../../hooks/useLoad';
import { api } from '../../services/api';
import { formatPrice, parseTime } from '../../utils/labels';
import { refreshUnread } from '../../utils/unread';
import Conversation from './Conversation';
import OfferView from './OfferView';

const TABS = [
  { id: 'all', label: 'All' },
  { id: 'received', label: 'Received' },
  { id: 'sent', label: 'Sent' },
  { id: 'offers', label: 'Offers' },
];

// "10:42" today, "Yesterday", otherwise "12 Nov".
function when(iso) {
  const date = parseTime(iso);
  if (!date) return '';
  const days = Math.floor((new Date().setHours(0, 0, 0, 0) - new Date(date).setHours(0, 0, 0, 0)) / 86_400_000);
  if (days === 0) return date.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false });
  if (days === 1) return 'Yesterday';
  return date.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
}

const preview = (item) => {
  if (item.status === 'REJECTED') return item.decline_reply ? `Declined: ${item.decline_reply}` : 'Declined';
  if (item.returned_at) return 'Returned';
  if (item.deal_closed_at) return 'Deal closed';
  if (item.status === 'CLOSED') return 'No longer available';
  if (item.status === 'ACCEPTED') return 'Accepted. You can chat now.';
  return item.message || 'Waiting for an answer';
};

// One row per enquiry and per offer that has not become a chat yet, newest first.
function rowsOf(received, sent, offersIn, offersOut) {
  const rows = [
    ...(received ?? []).map((item) => ({
      key: String(item.id), group: 'received', name: item.interested_user_name, photo: item.interested_user_avatar_url,
      line: `Enquiry · ${item.listing_title}`, preview: preview(item), at: item.created_at, unread: item.unread_count, item,
    })),
    ...(sent ?? []).map((item) => ({
      key: String(item.id), group: 'sent', name: item.listing_owner_name || 'The owner', photo: item.listing_owner_avatar_url,
      line: `Your enquiry · ${item.listing_title}`, preview: preview(item), at: item.created_at, unread: item.unread_count, item,
    })),
  ];
  const chats = new Set(rows.map((row) => row.key));
  const offer = (o, incoming) => ({
    key: o.interest_id && chats.has(String(o.interest_id)) ? null : `offer-${o.id}`,
    group: 'offers', incoming, offer: o,
    name: incoming ? o.offerer_name : o.need_owner_name,
    photo: incoming ? o.offerer_avatar_url : null,
    line: incoming ? `Offer on your request · ${o.need_title}` : `Your offer · ${o.need_title}`,
    preview: o.status === 'DECLINED' ? 'Declined' : `Offered: ${o.listing_title}, ${formatPrice(o.listing_price, o.listing_price_unit)}`,
    at: o.created_at, unread: 0,
  });
  return [...rows, ...(offersIn ?? []).map((o) => offer(o, true)), ...(offersOut ?? []).map((o) => offer(o, false))]
    .filter((row) => row.key)
    .sort((a, b) => (parseTime(b.at) ?? 0) - (parseTime(a.at) ?? 0));
}

export default function InboxPage() {
  const { key } = useParams();
  const navigate = useNavigate();
  const { token } = useAuth();
  const [tab, setTab] = useState('all');
  const received = useLoad(() => api.received(token), [token]);
  const sent = useLoad(() => api.sent(token), [token]);
  const offersIn = useLoad(() => api.offersReceived(token), [token]);
  const offersOut = useLoad(() => api.offersSent(token), [token]);

  const rows = rowsOf(received.data, sent.data, offersIn.data, offersOut.data);
  const shown = rows.filter((row) => tab === 'all' || row.group === tab);
  const selected = rows.find((row) => row.key === key);
  const loading = [received, sent].some((load) => load.status === 'loading');
  const failed = [received, sent, offersIn, offersOut].filter((load) => load.status === 'failed');

  const reload = async () => {
    await Promise.all([received.reload(), sent.reload(), offersIn.reload(), offersOut.reload()]);
    refreshUnread();
  };

  return (
    <main className={`ib${key ? ' has-open' : ''}`}>
      <section className="ib-list" aria-label="Conversations">
        <h1>Inbox</h1>
        <TypeTabs className="ib-tabs" label="Show" options={TABS} value={tab} onChange={setTab} />
        {failed.length > 0 && <InlineError error={failed[0].error} context="generic" onRetry={reload} />}
        {loading && !rows.length && <p className="ib-muted">Loading…</p>}
        <ul>
          {shown.map((row) => (
            <li key={row.key}>
              <Link to={`/inbox/${row.key}`} aria-current={row.key === key ? 'true' : undefined} className="ib-row">
                {row.photo ? <img className="ib-av" src={row.photo} alt="" /> : <span className="ib-av" aria-hidden="true">{initialsOf(row.name)}</span>}
                <span className="ib-row-text">
                  <span className="ib-row-top">
                    <b>{row.name}</b>
                    {row.unread > 0 ? <span className="ib-unread" aria-label={`${row.unread} unread`}>{row.unread}</span> : <time>{when(row.at)}</time>}
                  </span>
                  <span className="ib-row-line">{row.line}</span>
                  <span className="ib-row-preview">{row.preview}</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
        {!loading && !shown.length && !failed.length && (
          <EmptyState icon="inbox" title="Nothing here yet" action={<Button variant="secondary" to="/listings">Browse listings</Button>}>
            Enquiries and offers show up here.
          </EmptyState>
        )}
      </section>

      <SectionBoundary name="conversation" context="generic">
        {!key ? (
          <section className="ib-none"><p>Choose a conversation to see it here.</p></section>
        ) : key.startsWith('offer-') ? (
          selected ? <OfferView key={key} row={selected} onDone={async (interestId) => { await reload(); if (interestId) navigate(`/inbox/${interestId}`, { replace: true }); }} />
            : <section className="ib-none"><p>{offersIn.status === 'loading' ? 'Loading…' : 'This offer is no longer here.'} <Link to="/inbox">Back to Inbox</Link></p></section>
        ) : (
          <Conversation key={key} id={key} enquiry={selected?.item} onChange={reload} />
        )}
      </SectionBoundary>
    </main>
  );
}
