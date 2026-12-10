import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { InlineError, SectionBoundary } from '../../components/Section';
import { initialsOf } from '../../components/shell/AccountMenu';
import { Button, EmptyState, Icon, TypeTabs } from '../../components/ui/index.js';
import { useAuth } from '../../context/AuthContext';
import { useLoad } from '../../hooks/useLoad';
import { api } from '../../services/api';
import { formatPrice, parseTime } from '../../utils/labels';
import { refreshUnread } from '../../utils/unread';
import { isRecordId } from '../../utils/validate';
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
      title: item.listing_title, role: 'Enquiry', thumb: item.listing_image_url,
      line: `Enquiry · ${item.listing_title}`, preview: preview(item), at: item.created_at, unread: item.unread_count, item,
    })),
    ...(sent ?? []).map((item) => ({
      key: String(item.id), group: 'sent', name: item.listing_owner_name || 'The owner', photo: item.listing_owner_avatar_url,
      title: item.listing_title, role: 'Your enquiry', thumb: item.listing_image_url,
      line: `Your enquiry · ${item.listing_title}`, preview: preview(item), at: item.created_at, unread: item.unread_count, item,
    })),
  ];
  const chats = new Set(rows.map((row) => row.key));
  const offer = (o, incoming) => ({
    key: o.interest_id && chats.has(String(o.interest_id)) ? null : `offer-${o.id}`,
    group: 'offers', incoming, offer: o,
    name: incoming ? o.offerer_name : o.need_owner_name,
    photo: incoming ? o.offerer_avatar_url : null,
    title: o.need_title, role: incoming ? 'Offer on your request' : 'Your offer', thumb: null,
    line: incoming ? `Offer on your request · ${o.need_title}` : `Your offer · ${o.need_title}`,
    preview: o.status === 'DECLINED' ? 'Declined' : `Offered: ${o.listing_title}, ${formatPrice(o.listing_price, o.listing_price_unit)}`,
    at: o.created_at, unread: 0,
  });
  return [...rows, ...(offersIn ?? []).map((o) => offer(o, true)), ...(offersOut ?? []).map((o) => offer(o, false))]
    .filter((row) => row.key)
    .sort((a, b) => (parseTime(b.at) ?? 0) - (parseTime(a.at) ?? 0));
}

// Where an enquiry or offer stands, in a word. "Needs your answer" is the one thing that is waiting on you.
function stateOf(row) {
  if (row.offer) {
    if (row.offer.status === 'DECLINED') return { text: 'Declined', tone: 'off' };
    return row.incoming ? { text: 'Needs your answer', tone: 'action' } : { text: 'Offer sent', tone: 'info' };
  }
  const item = row.item;
  if (item.status === 'REJECTED') return { text: 'Declined', tone: 'off' };
  if (item.returned_at) return { text: 'Returned', tone: '' };
  if (item.deal_closed_at) return { text: 'Deal closed', tone: '' };
  if (item.status === 'CLOSED') return { text: 'Closed', tone: '' };
  if (item.status === 'ACCEPTED') return { text: 'Chatting', tone: 'live' };
  return row.group === 'received' ? { text: 'Needs your answer', tone: 'action' } : { text: 'Waiting for an answer', tone: 'info' };
}

// One block per person. The API has no member id on sent enquiries, so people are told apart by name and photo.
function groupsOf(rows) {
  const groups = [];
  const byPerson = new Map();
  rows.forEach((row) => {
    const id = `${String(row.name).toLowerCase()}|${row.photo || ''}`;
    if (!byPerson.has(id)) {
      const group = { id, name: row.name, photo: row.photo, rows: [], attention: 0 };
      byPerson.set(id, group);
      groups.push(group);
    }
    const group = byPerson.get(id);
    group.rows.push(row);
    group.attention += Math.max(row.unread || 0, row.state.tone === 'action' ? 1 : 0);
  });
  return groups;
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

  const [query, setQuery] = useState('');
  const rows = rowsOf(received.data, sent.data, offersIn.data, offersOut.data).map((row) => ({ ...row, state: stateOf(row) }));
  const needle = query.trim().toLowerCase();
  const shown = rows
    .filter((row) => tab === 'all' || row.group === tab)
    .filter((row) => !needle || [row.name, row.title, row.preview, row.state.text].some((text) => String(text ?? '').toLowerCase().includes(needle)));
  const groups = groupsOf(shown);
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
        <div className="ib-search">
          <Icon name="search" size={18} />
          <input type="search" aria-label="Search people or items" placeholder="Search people or items" value={query} onChange={(event) => setQuery(event.target.value)} />
        </div>
        <TypeTabs className="ib-tabs" label="Show" options={TABS} value={tab} onChange={setTab} />
        {failed.length > 0 && <InlineError error={failed[0].error} context="generic" onRetry={reload} />}
        {loading && !rows.length && <p className="ib-muted">Loading…</p>}
        <ul className="ib-groups">
          {groups.map((group) => (
            <li key={group.id} className="ib-group">
              <div className="ib-person">
                {group.photo ? <img className="ib-av" src={group.photo} alt="" /> : <span className="ib-av" aria-hidden="true">{initialsOf(group.name)}</span>}
                <span className="ib-person-name">
                  <b>{group.name}</b>
                  <small>{group.rows.length === 1 ? '1 conversation' : `${group.rows.length} conversations`}</small>
                </span>
                {group.attention > 0 && <span className="ib-unread" aria-label={`${group.attention} waiting for you`}>{group.attention}</span>}
              </div>
              <ul>
                {group.rows.map((row) => (
                  <li key={row.key}>
                    <Link to={`/inbox/${row.key}`} aria-current={row.key === key ? 'true' : undefined} className="ib-row">
                      {row.thumb ? <img className="ib-thumb" src={row.thumb} alt="" /> : <span className="ib-thumb" aria-hidden="true"><Icon name="image" size={18} /></span>}
                      <span className="ib-row-text">
                        <span className="ib-row-top">
                          <span className="ib-row-title">{row.title}</span>
                          {row.unread > 0 ? <span className="ib-unread" aria-label={`${row.unread} unread`}>{row.unread}</span> : <time>{when(row.at)}</time>}
                        </span>
                        <span className="ib-row-meta">{row.role}<span className={`ib-chip${row.state.tone ? ` is-${row.state.tone}` : ''}`}>{row.state.text}</span></span>
                        <span className="ib-row-preview">{row.preview}</span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
        {!loading && !shown.length && !failed.length && (
          <EmptyState icon="inbox" title={needle ? 'No matches' : 'Nothing here yet'} action={needle ? undefined : <Button variant="secondary" to="/listings">Browse listings</Button>}>
            {needle ? 'Try a different name or item.' : 'Enquiries and offers show up here.'}
          </EmptyState>
        )}
      </section>

      <SectionBoundary name="conversation" context="generic">
        {!key ? (
          <section className="ib-none"><p>Choose a conversation to see it here.</p></section>
        ) : key.startsWith('offer-') ? (
          selected ? <OfferView key={key} row={selected} onDone={async (interestId) => { await reload(); if (interestId) navigate(`/inbox/${interestId}`, { replace: true }); }} />
            : <section className="ib-none"><p>{offersIn.status === 'loading' ? 'Loading…' : 'This offer is no longer here.'} <Link to="/inbox">Back to Inbox</Link></p></section>
        ) : !isRecordId(key) ? (
          <section className="ib-none"><p>This conversation could not be found. <Link to="/inbox">Back to Inbox</Link></p></section>
        ) : (
          <Conversation key={key} id={key} enquiry={selected?.item} onChange={reload} />
        )}
      </SectionBoundary>
    </main>
  );
}
