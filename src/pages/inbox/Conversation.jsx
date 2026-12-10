import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import ConfirmDialog from '../../components/ConfirmDialog';
import ContactReveal from '../../components/ContactReveal';
import { InlineError } from '../../components/Section';
import { Field, FormError } from '../../components/Ui';
import { initialsOf } from '../../components/shell/AccountMenu';
import { Button, Icon } from '../../components/ui/index.js';
import { useAuth } from '../../context/AuthContext';
import { useForm } from '../../hooks/useForm';
import { useMediaQuery } from '../../hooks/useMediaQuery';
import { api, toFailure } from '../../services/api';
import { newKey } from '../../utils/idempotency';
import {
  CLOSE_DEAL_VERBS, DECLINE_REPLIES, LISTING_STATUSES, formatDate, formatDateTime, formatPrice, hasChat, labelOf,
} from '../../utils/labels';
import { CHAT_GONE_MESSAGE, failureCopy } from '../../utils/messages';
import { refreshUnread } from '../../utils/unread';
import { LIMITS, cleanText, validateReport } from '../../utils/validate';

// How often the open chat asks for new messages. The tab pauses while hidden.
const POLL_MS = 4000;
const WANTS = { SELL: 'buy', RENT: 'rent', LEND: 'borrow', GIVEAWAY: 'pick up' };

function closedReason(chat) {
  if (chat.blocked_by_me) return 'You blocked this person. Unblock them to message again.';
  if (chat.status === 'PENDING') return chat.i_am_owner ? 'Accept the enquiry to start chatting.' : `Waiting for ${chat.other_name} to accept.`;
  if (chat.status === 'REJECTED') return 'This enquiry was declined.';
  if (chat.returned_at) return 'The item was returned, so this chat is closed.';
  if (chat.status === 'CLOSED' && !chat.deal_closed_at) return 'This item is no longer available, so this chat is closed.';
  return 'You cannot send messages in this chat.';
}

// Requested → Accepted → Contact shared → Deal closed → Returned (rentals and loans only).
function stepsOf(chat, revealed) {
  const accepted = chat.status === 'ACCEPTED' || Boolean(chat.deal_closed_at);
  const steps = [
    { label: 'Requested', done: accepted },
    { label: 'Accepted', done: accepted && (revealed || Boolean(chat.deal_closed_at)) },
    { label: 'Contact shared', done: Boolean(chat.deal_closed_at) },
    { label: 'Deal closed', done: Boolean(chat.deal_closed_at) },
  ];
  if (['RENT', 'LEND'].includes(chat.listing_type)) steps.push({ label: 'Returned', done: Boolean(chat.returned_at) });
  // The first step not yet done is where things stand.
  const current = chat.returned_at ? -1 : steps.findIndex((step) => !step.done);
  return steps.map((step, i) => ({ ...step, current: i === current }));
}

const NEXT = { Requested: 'Requested · waiting to be accepted', Accepted: 'Accepted · next: share contact', 'Contact shared': 'Contact shared · next: close the deal', 'Deal closed': 'Accepted · next: close the deal', Returned: 'Deal closed · next: return it' };

function ReportDialog({ name, onSend, onClose }) {
  const form = useForm({ reason: '' }, validateReport, ['reason']);
  const submit = () => form.handleSubmit(async (values) => onSend(values.reason.trim()))({ preventDefault() {}, currentTarget: null });
  return (
    <ConfirmDialog title={`Report ${name}`} confirmLabel="Send report" tone="danger" busy={form.busy} onConfirm={submit} onCancel={onClose}>
      <Field label="What went wrong?" error={form.error('reason')} hint={`${form.values.reason.trim().length} / ${LIMITS.report[1]}`}>
        <textarea {...form.bind('reason')} maxLength={LIMITS.report[1]} />
      </Field>
      <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
    </ConfirmDialog>
  );
}

export default function Conversation({ id, enquiry, onChange }) {
  const { token, user } = useAuth();
  const phone = useMediaQuery('(max-width: 1023px)');
  const [chat, setChat] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loadError, setLoadError] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const [sendFailed, setSendFailed] = useState(null);
  const [pollError, setPollError] = useState('');
  const [actionError, setActionError] = useState('');
  const [notice, setNotice] = useState('');
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(null);
  const [reporting, setReporting] = useState(false);
  const [revealed, setRevealed] = useState(false);
  const [sheet, setSheet] = useState(false);
  const repliesRef = useRef(null);
  // The enquiry no longer exists (404): polling stops for good and the chat says so.
  const [gone, setGone] = useState(false);
  const lastId = useRef(0);
  // One key for the message in the box: retry resends the same message, so it cannot arrive twice.
  const sendKey = useRef(null);
  const loaded = useRef(false);
  const inFlight = useRef(false);
  const list = useRef(null);
  const alive = useRef(true);

  const poll = useCallback(async () => {
    const { messages: incoming, ...state } = await api.chat(id, lastId.current, token);
    if (!alive.current) return;
    loaded.current = true;
    setChat(state);
    setPollError('');
    if (incoming.length) {
      lastId.current = incoming[incoming.length - 1].id;
      // Merge by id: a message I just sent can also arrive through the next poll.
      setMessages((current) => {
        const seen = new Set(current.map((message) => message.id));
        return [...current, ...incoming.filter((message) => !seen.has(message.id))];
      });
    }
  }, [id, token]);

  // A 404 is final: asking again every few seconds cannot bring the enquiry back.
  const endIfGone = (err) => {
    if (err?.status !== 404) return false;
    setGone(true);
    onChange?.();
    return true;
  };

  useEffect(() => {
    if (gone) return undefined;
    alive.current = true;
    let timer = null;
    const tick = () => {
      // Skip a turn while the last one is still on its way.
      if (inFlight.current) return;
      inFlight.current = true;
      poll()
        .then(() => refreshUnread())
        .catch((err) => {
          if (!alive.current || err?.name === 'AbortError') return;
          if (endIfGone(err)) {
            clearInterval(timer);
            return;
          }
          // Only the first load is fatal; a hiccup later keeps the conversation on screen.
          const failure = failureCopy(toFailure(err), 'generic');
          if (loaded.current) setPollError(failure.text);
          else setLoadError(failure);
        })
        .finally(() => { inFlight.current = false; });
    };
    tick();
    timer = setInterval(() => document.visibilityState === 'visible' && tick(), POLL_MS);
    return () => {
      alive.current = false;
      inFlight.current = false;
      clearInterval(timer);
    };
  }, [poll, attempt, gone]);

  useEffect(() => {
    if (list.current) list.current.scrollTop = list.current.scrollHeight;
  }, [messages.length]);

  // One place for "call the API, say what happened, refresh the screen".
  const act = async (call, done) => {
    setBusy(true);
    setActionError('');
    setNotice('');
    try {
      await call();
      // Refresh first, so the notice never appears next to a screen that still shows the old state.
      await poll();
      await onChange?.();
      if (done) setNotice(done);
    } catch (err) {
      if (!endIfGone(err)) setActionError(failureCopy(toFailure(err), 'generic').text);
    } finally {
      setBusy(false);
      setConfirm(null);
    }
  };

  const send = async () => {
    const body = cleanText(draft); // a message of zero-width characters is empty, as on the server
    if (!body || sending) return;
    setSending(true);
    setActionError('');
    setSendFailed(null);
    try {
      sendKey.current ??= newKey();
      await api.sendMessage(id, body, token, sendKey.current);
      sendKey.current = null;
      setDraft('');
      await poll();
    } catch (err) {
      // The text stays in the box, so it is never lost; one line and a tap to try again.
      if (!endIfGone(err)) setSendFailed(failureCopy(toFailure(err), 'chat'));
    } finally {
      setSending(false);
    }
  };

  if (gone) {
    return (
      <section className="ib-none">
        <p role="status">{CHAT_GONE_MESSAGE}</p>
        <Button variant="secondary" to="/inbox">Back to Inbox</Button>
      </section>
    );
  }

  if (loadError) {
    return (
      <section className="ib-none">
        <InlineError text={loadError.text} action={loadError.action} onRetry={() => { setLoadError(null); setAttempt((n) => n + 1); }} />
        <Button variant="secondary" to="/inbox">Back to Inbox</Button>
      </section>
    );
  }

  if (!chat) return <section className="ib-none"><p>Loading chat…</p></section>;

  const name = chat.other_name;
  const first = name.split(' ')[0];
  const itemOut = chat.listing_status === 'RENTED';
  const canClose = chat.i_am_owner && chat.status === 'ACCEPTED' && chat.listing_status === 'ACTIVE';
  const verb = CLOSE_DEAL_VERBS[chat.listing_type];
  const resulting = ['SELL', 'GIVEAWAY'].includes(chat.listing_type) ? 'SOLD' : 'RENTED';
  const steps = stepsOf(chat, revealed);
  const current = steps.find((step) => step.current);

  const accept = () => setConfirm({
    title: `Accept ${first}'s enquiry?`,
    body: 'A chat opens, and you will both be able to see each other\'s phone and email.',
    confirmLabel: 'Accept',
    run: () => act(() => api.accept(id, token), 'Enquiry accepted. You can chat now.'),
  });
  const decline = (reply) => act(() => api.reject(id, token, reply), 'Enquiry declined.');
  const closeDeal = () => setConfirm({
    title: `Close the deal with ${first}?`,
    body: `“${chat.listing_title}” will show as ${labelOf(LISTING_STATUSES, resulting).toLowerCase()}, and every other open enquiry will be closed and told it is no longer available.`,
    confirmLabel: `${verb} ${first}`,
    run: () => act(() => api.closeDeal(id, token), `Deal closed: ${verb.toLowerCase()} ${name}.`),
  });
  const markReturned = () => setConfirm({
    title: 'Mark as returned?',
    body: `“${chat.listing_title}” will be available again.`,
    confirmLabel: 'Mark returned',
    run: () => act(() => api.markReturned(chat.listing_id, token), 'Marked as returned. The item is available again.'),
  });
  const toggleBlock = () => {
    if (chat.blocked_by_me) return act(() => api.unblockUser(id, token), 'Unblocked.');
    return setConfirm({
      title: `Block ${first}?`,
      body: 'Neither of you will be able to message the other or see contact details.',
      confirmLabel: 'Block',
      tone: 'danger',
      run: () => act(async () => { await api.blockUser(id, token); setRevealed(false); }, 'Blocked.'),
    });
  };

  const contact = hasChat(chat) && !chat.blocked_by_me && (
    <ContactReveal key={`${id}-${chat.blocked_by_me}`} interestId={chat.interest_id} token={token} name={name} onRevealed={() => setRevealed(true)} />
  );

  const deal = (
    <>
      <h2>This deal</h2>
      {chat.status === 'PENDING' && chat.i_am_owner && (
        <>
          <p>{first} wants to {WANTS[chat.listing_type]} your {chat.listing_title}. Accepting lets you chat and share contact details.</p>
          <Button icon="check" fullWidth disabled={busy} onClick={accept}>Accept enquiry</Button>
          <span className="ib-sub">Or decline with a reply</span>
          <div className="ib-replies" ref={repliesRef}>
            {DECLINE_REPLIES.map((reply) => <button key={reply} type="button" disabled={busy} onClick={() => decline(reply)}>{reply}</button>)}
            <button type="button" disabled={busy} onClick={() => decline()}>Decline without a note</button>
          </div>
        </>
      )}
      {chat.status === 'PENDING' && !chat.i_am_owner && <p>Waiting for {name} to accept. You will be told when they do.</p>}
      {chat.status === 'REJECTED' && <p>This enquiry was declined.{enquiry?.decline_reply ? ` They said: “${enquiry.decline_reply}”` : ''}</p>}
      {chat.status === 'CLOSED' && !chat.deal_closed_at && <p>This item is no longer available.</p>}

      {chat.reminder_pending && (
        <div className="ib-note">
          <p>This chat has been quiet for a while. Is the deal done, or is the item still available?</p>
          <Button variant="secondary" fullWidth disabled={busy} onClick={() => act(() => api.stillAvailable(id, token), 'Thanks. We will check in again later.')}>Still available</Button>
        </div>
      )}
      {!phone && contact}
      {canClose && <Button fullWidth disabled={busy} onClick={closeDeal}>Close deal with {first}</Button>}
      {chat.i_am_owner && itemOut && <Button fullWidth disabled={busy} onClick={markReturned}>Mark returned</Button>}
      {!chat.i_am_owner && chat.deal_closed_at && chat.received_confirmed === null && (
        <div className="ib-note">
          <p>{name} closed the deal with you. Did you get it?</p>
          <div className="ib-row-actions">
            <Button disabled={busy} onClick={() => act(() => api.answerReceived(id, true, token))}>Yes</Button>
            <Button variant="secondary" disabled={busy} onClick={() => act(() => api.answerReceived(id, false, token))}>No</Button>
          </div>
        </div>
      )}
      {chat.received_confirmed !== null && (
        <p className="ib-sub">
          {chat.i_am_owner
            ? chat.received_confirmed ? `${name} confirmed they got it.` : `${name} says they have not got it yet.`
            : chat.received_confirmed ? 'You confirmed you got it.' : 'You said you have not got it yet.'}
        </p>
      )}
      <div className="ib-safety">
        <button type="button" onClick={() => { setSheet(false); setReporting(true); }}><Icon name="flag" size={16} />Report</button>
        <button type="button" disabled={busy} onClick={() => { setSheet(false); toggleBlock(); }}>{chat.blocked_by_me ? 'Unblock' : 'Block'}</button>
      </div>
    </>
  );

  return (
    <>
      <section className="ib-chat" aria-label={`Chat with ${name}`}>
        <div className="ib-head">
          <Link className="ib-back" to="/inbox" aria-label="Back to Inbox"><Icon name="left" /></Link>
          {/* Phones hide the top and tab bars in a chat (same phone-only style as the back arrow). */}
          <Link className="ib-back" to="/" aria-label="Home"><Icon name="home" /></Link>
          {chat.other_avatar_url ? <img className="ib-av" src={chat.other_avatar_url} alt="" /> : <span className="ib-av" aria-hidden="true">{initialsOf(name)}</span>}
          <div className="ib-who">
            <b>{name}{chat.other_verified && <span className="ib-verified"><Icon name="shield" size={16} />Verified email</span>}</b>
            <span>{chat.listing_title} · {formatPrice(chat.price, chat.price_unit)}</span>
          </div>
          <Link className="ib-item" to={`/listings/${chat.listing_id}`}>
            {enquiry?.listing_image_url ? <img src={enquiry.listing_image_url} alt="" /> : <span aria-hidden="true" />}
            <span><b>{chat.listing_title}</b><small>{formatPrice(chat.price, chat.price_unit)}</small></span>
          </Link>
          <button type="button" className="ib-info" aria-label="About this deal" aria-expanded={sheet} onClick={() => setSheet((v) => !v)}><Icon name="info" /></button>
        </div>

        <ol className="ib-track">
          {steps.map((step) => (
            <li key={step.label} className={step.done ? 'is-done' : step.current ? 'is-current' : ''} aria-current={step.current ? 'step' : undefined}>
              <span aria-hidden="true">{step.done && <Icon name="check" size={16} />}</span>{step.label}
            </li>
          ))}
        </ol>
        <div className="ib-track-mini" aria-hidden="true">
          {steps.map((step) => <i key={step.label} className={step.done || step.current ? 'is-on' : ''} />)}
          <span>{current ? NEXT[current.label] ?? current.label : 'Complete'}</span>
        </div>

        {pollError && <p role="alert" className="error">{pollError}</p>}
        {actionError && <p role="alert" className="error">{actionError}</p>}
        {notice && <p role="status" className="flash">{notice}</p>}

        <div className="ib-messages" ref={list} aria-live="polite">
          {enquiry?.message && (
            <>
              <p className="ib-day">{formatDate(enquiry.created_at)}</p>
              <div className={`ib-bubble${chat.i_am_owner ? '' : ' is-mine'}`}><p>{enquiry.message}</p><small>{formatDateTime(enquiry.created_at)}</small></div>
            </>
          )}
          {hasChat(chat) && <p className="ib-event">{chat.i_am_owner ? 'You accepted.' : `${first} accepted.`} You can chat now.</p>}
          {messages.map((message) => (
            <div key={message.id} className={`ib-bubble${message.sender_id === user.id ? ' is-mine' : ''}`}>
              <p>{message.body}</p>
              <small>{formatDateTime(message.created_at)}</small>
            </div>
          ))}
        </div>

        {phone && contact && <div className="ib-contact">{contact}</div>}
        {sendFailed && <InlineError text={sendFailed.text} action={sendFailed.action} onRetry={send} />}
        {chat.can_send ? (
          <form className="ib-composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
            <textarea
              aria-label="Message"
              placeholder="Message"
              value={draft}
              maxLength={LIMITS.chatMessage}
              rows={1}
              onChange={(event) => { sendKey.current = null; setDraft(event.target.value); }}
              // While an input method is still composing a word, Enter belongs to it.
              onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send(); } }}
            />
            <button type="submit" disabled={sending || !cleanText(draft)} aria-label="Send message"><Icon name="send" /><span>Send</span></button>
          </form>
        ) : chat.status === 'PENDING' && chat.i_am_owner && !chat.blocked_by_me ? (
          // The owner decides here, in the chat. Decline opens the reply choices: the sheet on phones, the panel beside the chat on laptops.
          <div className="ib-decide">
            <Button icon="check" disabled={busy} onClick={accept}>Accept enquiry</Button>
            <Button variant="secondary" disabled={busy} onClick={() => { setSheet(true); setTimeout(() => repliesRef.current?.querySelector('button')?.focus()); }}>Decline</Button>
          </div>
        ) : (
          <p className="ib-closed">{closedReason(chat)}</p>
        )}
      </section>

      <aside className={`ib-deal${sheet ? ' is-open' : ''}`} aria-label="This deal">{deal}</aside>
      {sheet && <button type="button" className="ib-scrim" aria-label="Close deal panel" onClick={() => setSheet(false)} />}

      {confirm && (
        <ConfirmDialog title={confirm.title} body={confirm.body} confirmLabel={confirm.confirmLabel} tone={confirm.tone} busy={busy} onConfirm={confirm.run} onCancel={() => setConfirm(null)} />
      )}
      {reporting && (
        <ReportDialog
          name={name}
          onClose={() => setReporting(false)}
          onSend={async (reason) => {
            await api.reportUser(id, reason, token);
            setReporting(false);
            setNotice('Thanks. An admin will look into it.');
          }}
        />
      )}
    </>
  );
}
