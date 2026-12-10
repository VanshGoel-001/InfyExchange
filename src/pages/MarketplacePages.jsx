import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Link, useLocation, useParams, useNavigate } from 'react-router-dom';
import { Field, Flash, FormError, PhoneField } from '../components/Ui';
import VerifyEmail from '../components/VerifyEmail';
import Gallery from '../components/Gallery';
import ListingTile from '../components/ListingTile';
import { api } from '../services/api';
import { useLoad } from '../hooks/useLoad';
import { InlineError, SectionBoundary, SkeletonList } from '../components/Section';
import { Badge, Banner, Button, Icon, MemberChip, PriceTag } from '../components/ui/index.js';
import { categoryLabel, findCategory } from '../utils/categories';
import { TYPE_TONE, timeAgo } from '../utils/listingView';
import { CONDITIONS, LISTING_STATUSES, ROLES, formatDate, labelOf, parseTime } from '../utils/labels';
import { LIMITS, isRecordId, normalizePhone, phoneProblem, validateInterest } from '../utils/validate';
import { toggleSaved, useSaved } from '../utils/saved';
import { useAuth } from '../context/AuthContext';
import { useForm } from '../hooks/useForm';
import { useMediaQuery } from '../hooks/useMediaQuery';

const firstName = (item) => item.owner_name?.split(' ')[0] || 'the owner';

// What has been typed and whether it was sent. Held by the page, not the panel: the panel moves between the
// side column and the phone sheet, and what someone typed must survive that.
function useEnquiry(id) {
  const { token, user, refreshUser } = useAuth();
  const [sent, setSent] = useState(null);
  // An enquiry sent earlier (or on another device) is still an enquiry: the page must not offer the form again.
  const earlier = useLoad(() => (token ? api.sent(token) : Promise.resolve([])), [token]);
  const placed = sent || (earlier.data ?? []).find((enquiry) => String(enquiry.listing_id) === String(id)) || null;
  // Asked for once, with the first enquiry; after that the saved number is used.
  const needsPhone = Boolean(user) && !user.phone;
  const form = useForm(
    { message: '', phone: '' },
    (v) => ({ ...validateInterest(v), ...(needsPhone && phoneProblem(v.phone) ? { phone: phoneProblem(v.phone) } : {}) }),
    ['message', 'phone'],
    { context: 'enquiry' }
  );
  const { bind, values, error } = form;

  const send = form.handleSubmit(async () => {
    const created = await api.createInterest(
      id,
      { message: values.message.trim(), ...(needsPhone ? { phone: normalizePhone(values.phone) } : {}) },
      token,
      form.idempotencyKey()
    );
    setSent(created?.id ? created : { id: null, status: 'PENDING' });
    if (needsPhone) refreshUser().catch(() => {});
  });

  return { form, bind, values, error, send, placed, needsPhone };
}

// The six states of the action card: your own listing, gone, logged out, email unconfirmed, sent, and the form.
function InterestPanel({ item, enquiry }) {
  const { token, user } = useAuth();
  const { form, bind, values, error, send, placed, needsPhone } = enquiry;

  if (user?.id === item.owner_id) {
    return (
      <div className="ld-state">
        <h2>This is your listing</h2>
        {item.status !== 'ACTIVE' && <p><b>{labelOf(LISTING_STATUSES, item.status)}</b></p>}
        <p>Enquiries from other trainees appear in your Inbox.</p>
        <Button to="/inbox" fullWidth>Open Inbox</Button>
      </div>
    );
  }

  // Someone you already wrote to: say where it stands and take them straight to the chat once it is open.
  if (placed && (item.status === 'ACTIVE' || placed.status === 'ACCEPTED')) {
    const to = placed.id ? `/inbox/${placed.id}` : '/inbox';
    if (placed.status === 'ACCEPTED') {
      return (
        <div className="ld-state" role="status">
          <h2>{firstName(item)} accepted your enquiry</h2>
          <p>You can chat now, and ask to see their contact details there.</p>
          <Button to={to} icon="message" size="lg" fullWidth>Chat with {firstName(item)}</Button>
        </div>
      );
    }
    if (placed.status === 'REJECTED') {
      return (
        <div className="ld-state" role="status">
          <h2>Enquiry declined</h2>
          <p>{placed.decline_reply ? `${firstName(item)} said: ${placed.decline_reply}` : `${firstName(item)} could not take this one.`}</p>
          <Button variant="secondary" to="/listings" fullWidth>Browse other listings</Button>
        </div>
      );
    }
    if (placed.status === 'PENDING') {
      return (
        <div className="ld-state" role="status">
          <h2>Enquiry sent</h2>
          <p>{firstName(item)} will see it in your Inbox. If they accept, you can chat and see their contact details there.</p>
          <Button variant="secondary" to={to} fullWidth>View your enquiry</Button>
        </div>
      );
    }
  }

  if (item.status !== 'ACTIVE') {
    return (
      <div className="ld-state">
        <h2>No longer available</h2>
        <p>This item is marked as {labelOf(LISTING_STATUSES, item.status).toLowerCase()}.</p>
        <Button variant="secondary" to="/listings" fullWidth>Browse other listings</Button>
      </div>
    );
  }

  if (!token) {
    const next = encodeURIComponent(`/listings/${item.id}`);
    return (
      <div className="ld-state">
        <h2>Interested in this listing?</h2>
        <p>Log in to send {firstName(item)} an enquiry. It only takes a moment.</p>
        <Button to={`/login?next=${next}`} fullWidth size="lg">Log in to continue</Button>
        <p>New here? <Link to={`/register?next=${next}`}>Create an account</Link></p>
      </div>
    );
  }

  if (user && user.email_verified === false && !placed) {
    return (
      <div className="ld-state">
        <VerifyEmail reason="Confirm your email address before you send an enquiry." />
      </div>
    );
  }

  return (
    <form className="ld-form" onSubmit={send} noValidate>
      <Field label={`Message to ${firstName(item)} (optional)`} error={error('message')} hint={`${values.message.trim().length} / ${LIMITS.message[1]}`}>
        <textarea {...bind('message')} maxLength={LIMITS.message[1]} rows={4} placeholder="Is it still available? I can pick it up this evening." />
      </Field>
      {needsPhone && (
        <>
          <PhoneField {...bind('phone')} error={error('phone')} label="Your phone number" />
          <p className="ld-hint">Asked once. Saved to your profile.</p>
        </>
      )}
      <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
      <Button type="submit" icon="send" size="lg" fullWidth loading={form.busy}>{form.busy ? 'Sending…' : 'Send enquiry'}</Button>
      <p className="ld-private"><Icon name="lock" size={16} /><span>Your phone and email are shared only if {firstName(item)} accepts.</span></p>
    </form>
  );
}

/** A quiet "Report this listing" button for logged-in members who do not own it. */
function ReportListing({ item }) {
  const { token, user } = useAuth();
  const [open, setOpen] = useState(false);
  const [sent, setSent] = useState(false);
  const form = useForm({ reason: '' }, (v) => (v.reason.trim().length < 5 ? { reason: 'Say a little more about what is wrong.' } : {}), ['reason'], { context: 'enquiry' });

  if (!user || user.id === item.owner_id) return null;

  const send = form.handleSubmit(async (values) => {
    await api.reportListing(item.id, values.reason.trim(), token);
    setSent(true);
  });

  if (sent) return <p className="ld-report-note" role="status">Thank you. The admins will look at it.</p>;

  return open ? (
    <form className="ld-report" onSubmit={send} noValidate>
      <Field label="What is wrong with this listing?" error={form.error('reason')} hint="For example: something that is not allowed on campus.">
        <textarea {...form.bind('reason')} maxLength={500} rows={3} />
      </Field>
      <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
      <div className="ld-row">
        <Button type="submit" variant="danger" loading={form.busy}>{form.busy ? 'Sending…' : 'Send report'}</Button>
        <Button variant="secondary" onClick={() => setOpen(false)} disabled={form.busy}>Cancel</Button>
      </div>
    </form>
  ) : (
    <button type="button" className="ld-report-link" onClick={() => setOpen(true)}><Icon name="flag" size={16} />Report this listing</button>
  );
}

// Keeps the writer's line breaks and shows six lines until "Read more" is pressed.
function Description({ text }) {
  const body = useRef(null);
  const [open, setOpen] = useState(false);
  const [long, setLong] = useState(false);

  useLayoutEffect(() => {
    const check = () => {
      const el = body.current;
      if (el && !open) setLong(el.scrollHeight > el.clientHeight + 1);
    };
    check();
    window.addEventListener('resize', check);
    return () => window.removeEventListener('resize', check);
  }, [text, open]);

  return (
    <section className="ld-about">
      <h2>About this item</h2>
      <p ref={body} className={open ? '' : 'is-clamped'}>{text}</p>
      {(long || open) && (
        <button type="button" className="ld-more" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
          {open ? 'Show less' : 'Read more'}
        </button>
      )}
    </section>
  );
}

function Similar({ item }) {
  const category = findCategory(item.category)?.main?.slug ?? item.category;
  const load = useLoad(() => api.listings({ category, limit: 5 }), [category]);
  const others = (Array.isArray(load.data) ? load.data : []).filter((other) => other.id !== item.id).slice(0, 4);
  if (!others.length) return null;
  return (
    <section className="ld-similar" aria-labelledby="ld-similar">
      <h2 id="ld-similar">Similar on campus</h2>
      <div className="br-grid">{others.map((other) => <ListingTile key={other.id} item={other} />)}</div>
    </section>
  );
}

function ListingDetail({ id }) {
  const navigate = useNavigate();
  // Arrived straight from the posting form (it hands over a "your listing is live" notice).
  const justPosted = Boolean(useLocation().state?.notice);
  const saved = useSaved(Number(id));
  const sheet = useRef(null);
  const phone = useMediaQuery('(max-width: 639px)');
  const enquiry = useEnquiry(id);
  // Three different answers: still loading, the server says there is no such listing, or the request failed.
  // An id that cannot exist (letters, 0, past the database's range) is not asked for: it is simply not found.
  const load = useLoad(() => (isRecordId(id) ? api.listing(id) : Promise.resolve(null)), [id]);
  const item = load.status === 'ready' ? load.data : null;

  useEffect(() => {
    if (!item) return undefined;
    const before = document.title;
    document.title = `${item.title} · InfyExchange`;
    return () => {
      document.title = before;
    };
  }, [item]);

  if (load.status === 'loading') {
    return <main className="ld"><SkeletonList rows={3} /></main>;
  }

  if (!item) {
    const gone = !isRecordId(id) || load.error?.kind === 'notfound';
    return (
      <main className="ld">
        {gone ? (
          <Banner tone="warning" title="This listing could not be found">It may have been removed.</Banner>
        ) : (
          <InlineError error={load.error} context="listings" onRetry={load.reload} />
        )}
        <p><Button to="/listings">Back to all listings</Button></p>
      </main>
    );
  }

  const tone = TYPE_TONE[item.listing_type] ?? 'sale';
  const found = findCategory(item.category);
  const joined = parseTime(item.owner_joined)?.toLocaleDateString('en-IN', { month: 'short', year: 'numeric' });
  const details = [
    ['Category', found?.main && found.main.label !== found.label ? `${found.main.label} › ${found.label}` : categoryLabel(item.category)],
    ...(item.brand ? [['Brand', item.brand]] : []),
    ['Condition', labelOf(CONDITIONS, item.condition)],
    ['Pickup', item.location],
    ['Posted', formatDate(item.created_at)],
    ...(item.status !== 'ACTIVE' ? [['Availability', labelOf(LISTING_STATUSES, item.status)]] : []),
  ];

  const meet = <Banner tone="info" title="Meet on campus">Hand over in a shared space like the food court or hostel lobby.</Banner>;
  const panel = <SectionBoundary name="enquiry panel" context="enquiry"><InterestPanel item={item} enquiry={enquiry} /></SectionBoundary>;

  return (
    <main className="ld">
      <Flash><Link to="/">Back to Home</Link> · <Link to="/me/listings">Your posts</Link></Flash>
      <nav className="ld-crumbs" aria-label="Breadcrumb">
        <Link to="/listings"><Icon name="left" size={16} />Browse</Link>
        {found?.main && found.main.label !== found.label && <><span>/</span><Link to={`/listings?category=${found.main.slug}`}>{found.main.label}</Link></>}
        <span>/</span>
        <span aria-current="page">{categoryLabel(item.category)}</span>
      </nav>

      <div className="ld-grid">
        <div className="ld-photo">
          <SectionBoundary name="photos" context="generic"><Gallery images={item.images} title={item.title} category={item.category} /></SectionBoundary>
          <span className="ld-badge"><Badge tone={tone} /></span>
          {/* Back goes Home when the previous page is the just-submitted posting form, or there is none on this site (a shared link). */}
          <button type="button" className="ld-round ld-back" aria-label="Back" onClick={() => (justPosted || !(window.history.state?.idx > 0) ? navigate('/') : navigate(-1))}><Icon name="left" /></button>
          <Link className="ld-round ld-home" to="/" aria-label="Home"><Icon name="home" /></Link>
          <button type="button" className="ld-round ld-save" aria-pressed={saved} aria-label={saved ? 'Remove from saved' : 'Save listing'} onClick={() => toggleSaved(item.id)}>
            <Icon name="heart" filled={saved} />
          </button>
        </div>

        <aside className="ld-side">
          <div className="ld-card">
            <div className="ld-mobile-top"><Badge tone={tone} /><span>Posted {timeAgo(item.created_at)}</span></div>
            <h1>{item.title}</h1>
            <PriceTag type={tone} amount={item.price} unit={item.price_unit ?? undefined} size="lg" />
            <div className="ld-meta">
              <span><Icon name="pin" size={16} />{item.location}{phone ? ` · ${labelOf(CONDITIONS, item.condition)}` : ''}</span>
              <span><Icon name="clock" size={16} />Posted {timeAgo(item.created_at)}</span>
            </div>
            {!phone && panel}
          </div>
          <div className="ld-owner">
            <MemberChip
              name={item.owner_name}
              photo={item.owner_avatar_url ?? undefined}
              role={labelOf(ROLES, item.owner_role) || 'Trainee'}
              joined={joined}
              verified={item.owner_verified}
            />
          </div>
          {!phone && meet}
        </aside>

        <div className="ld-main">
          <SectionBoundary name="description" context="generic"><Description text={item.description} /></SectionBoundary>
          <section className="ld-details">
            <h2>Details</h2>
            <dl>
              {details.map(([name, value]) => (
                <div key={name}><dt>{name}</dt><dd>{value}</dd></div>
              ))}
            </dl>
          </section>
          {phone && meet}
          <SectionBoundary name="report" context="generic"><ReportListing item={item} /></SectionBoundary>
        </div>
      </div>

      <SectionBoundary name="similar listings" context="listings"><Similar item={item} /></SectionBoundary>

      <div className="ld-bar">
        <div>
          <PriceTag type={tone} amount={item.price} unit={item.price_unit ?? undefined} size="md" />
          <small>Pickup on campus</small>
        </div>
        <Button size="lg" fullWidth onClick={() => sheet.current?.showModal()}>{enquiry.placed?.status === 'ACCEPTED' ? 'Chat' : enquiry.placed ? 'See your enquiry' : item.status === 'ACTIVE' ? 'Enquire' : 'See status'}</Button>
      </div>

      {/* Stays mounted while closed, so a half-written message is still there when it is opened again. */}
      {phone && (
        <dialog ref={sheet} className="br-sheet ld-sheet" aria-label="Enquire about this listing" onClick={(e) => e.target === sheet.current && sheet.current.close()}>
          <div className="br-sheet-in">
            <div className="br-handle" aria-hidden="true" />
            <div className="br-sheet-head">
              <h2>Enquire</h2>
              <button type="button" className="br-sheet-close" aria-label="Close" onClick={() => sheet.current?.close()}><Icon name="x" /></button>
            </div>
            <div className="br-sheet-body ld-sheet-body">{panel}</div>
          </div>
        </dialog>
      )}
    </main>
  );
}

// Keyed by the id, so moving from one listing to another starts the page fresh.
export function DetailPage() {
  const { id } = useParams();
  return <ListingDetail key={id} id={id} />;
}
