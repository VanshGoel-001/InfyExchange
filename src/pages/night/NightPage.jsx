import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { InlineError, SectionBoundary } from '../../components/Section';
import AccountMenu from '../../components/shell/AccountMenu';
import Logo from '../../components/shell/Logo';
import NightSwitch from '../../components/shell/NightSwitch';
import { Button, FilterChip, Icon } from '../../components/ui/index.js';
import { useAuth } from '../../context/AuthContext';
import { useLoad } from '../../hooks/useLoad';
import { api } from '../../services/api';
import { CONDITIONS, formatRupees, labelOf, parseTime } from '../../utils/labels';
import { CHEAP, CRAVINGS, SHELVES, byNearest, isSnack, stickerKind } from '../../utils/night';
import CartDrawer from './CartDrawer';
import FoodCourts from './FoodCourts';
import { toggleInCart, useCart } from './cart';

const PER_SHELF = 6;
const BLOCK_KEY = 'infy_block';

const savedBlock = () => {
  try {
    return localStorage.getItem(BLOCK_KEY) || '';
  } catch {
    return '';
  }
};

// The night colours belong to this section: on while it is open, off the moment you leave.
function useNightTheme() {
  useEffect(() => {
    const root = document.documentElement;
    root.classList.add('ix-theme-switching');
    root.setAttribute('data-theme', 'night');
    const timer = setTimeout(() => root.classList.remove('ix-theme-switching'), 240);
    return () => {
      clearTimeout(timer);
      root.classList.remove('ix-theme-switching');
      root.removeAttribute('data-theme');
    };
  }, []);
}

function useClock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 30_000);
    return () => clearInterval(timer);
  }, []);
  return now.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit', hour12: true }).toLowerCase();
}

function Snack({ item, index, mine, inCart }) {
  const where = item.block_no ? `Block ${item.block_no}` : item.location;
  return (
    <article className="nc-item" aria-label={item.title}>
      <div className="nc-item-top">
        <Link to={`/listings/${item.id}`} className={`nc-sticker nc-rot-${index % 6} is-${stickerKind(item.category)}`}>
          {item.image_url ? <img src={item.image_url} alt={item.title} loading="lazy" /> : <span>{item.title}</span>}
        </Link>
        {!mine && (
          <button type="button" className="nc-add" aria-pressed={inCart} aria-label={inCart ? `Remove ${item.title} from your order` : `Add ${item.title}`} onClick={() => toggleInCart(item)}>
            <Icon name={inCart ? 'check' : 'plus'} />
          </button>
        )}
      </div>
      <div className={`nc-tape nc-tape-${(index % 3) + 1}`}>{item.price > 0 ? formatRupees(item.price) : 'Free'}</div>
      <Link to={`/listings/${item.id}`} className="nc-name">{item.title}</Link>
      <span className="nc-detail">{item.brand || labelOf(CONDITIONS, item.condition)}</span>
      <span className="nc-where">{mine ? `${where} · yours` : where}</span>
    </article>
  );
}

// The empty space on a short shelf invites the next seller.
function SellSlot() {
  return (
    <article className="nc-item">
      <div className="nc-item-top">
        <Link to="/listings/new" className="nc-slot"><Icon name="plus" />Your snack here</Link>
      </div>
      <div className="nc-tape nc-tape-2">Your price</div>
      <Link to="/listings/new" className="nc-name">Sell a snack</Link>
      <span className="nc-detail">Takes a minute</span>
    </article>
  );
}

function Shelf({ title, note, items, userId, cart, slot }) {
  const [all, setAll] = useState(false);
  const shown = all ? items : items.slice(0, PER_SHELF);
  return (
    <section className="nc-shelf" aria-label={title}>
      <div className="nc-shelf-head">
        <h3>{title}</h3>
        {note && <span>{note}</span>}
        {items.length > PER_SHELF && (
          <button type="button" aria-expanded={all} onClick={() => setAll((v) => !v)}>{all ? 'Show fewer' : `See all ${items.length}`}</button>
        )}
      </div>
      <div className={`nc-row${all ? ' is-all' : ''}`}>
        {shown.map((item, i) => <Snack key={item.id} item={item} index={i} mine={userId === item.owner_id} inCart={cart.some((line) => line.id === item.id)} />)}
        {slot && shown.length < PER_SHELF && <SellSlot />}
      </div>
    </section>
  );
}

export default function NightPage() {
  useNightTheme();
  const { user } = useAuth();
  const clock = useClock();
  const cart = useCart();
  const fridge = useRef(null);
  const [craving, setCraving] = useState('any');
  const [cheap, setCheap] = useState(false);
  const [block, setBlock] = useState(savedBlock);
  const [drawer, setDrawer] = useState(false);
  // Fixed filters: the food category, then snacks only. Nothing on this page can widen them.
  const load = useLoad(() => api.listings({ category: 'food-supplements', limit: 100 }), []);

  const snacks = (Array.isArray(load.data) ? load.data : []).filter(isSnack);
  const sellers = new Set(snacks.map((item) => item.owner_id)).size;
  const wanted = CRAVINGS.find((c) => c.id === craving).slugs;
  const pool = snacks.filter((item) => wanted.includes(item.category) && (!cheap || item.price < CHEAP));
  const mine = Number(block) >= 1 && Number(block) <= 100 ? Number(block) : 0;

  const hourAgo = Date.now() - 3_600_000;
  const fresh = pool.filter((item) => parseTime(item.created_at)?.getTime() > hourAgo);
  const justAdded = fresh.length ? fresh : pool.slice(0, PER_SHELF);

  const total = cart.reduce((sum, line) => sum + line.price, 0);
  const pickups = new Set(cart.map((line) => line.owner_id)).size;
  const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

  const chooseBlock = (value) => {
    const next = value.replace(/\D/g, '').slice(0, 3);
    setBlock(next);
    try {
      localStorage.setItem(BLOCK_KEY, next);
    } catch {
      // Remembering is a convenience only.
    }
  };

  return (
    <main className="nc">
      <div className="nc-bar" role="banner">
        <Logo />
        <nav aria-label="Main">
          <Link to="/listings">Browse</Link>
          <Link to="/needs">Requests</Link>
          <Link to="/listings/new">Post a listing</Link>
        </nav>
        <NightSwitch />
        <button type="button" className="nc-cart" onClick={() => setDrawer(true)}>Cart<span>{cart.length}</span></button>
        {user ? <AccountMenu /> : <Link className="nc-login" to="/login?next=%2Fnight">Log in</Link>}
      </div>

      <section className="nc-hero" aria-label="Night cravings">
        <img className="nc-hero-photo" src="/night/hero.webp" alt="A rolling shutter pulled most of the way down at night, warm light and steam coming from a small counter inside" />
        <div className="nc-hero-text">
          <h1><img src="/night/wordmark.svg" alt="Night cravings" width="480" height="197" /></h1>
          <p>Snacks from home and late batches, sold by trainees a few blocks away. Pick up on foot, pay when you get there.</p>
          {load.status === 'ready' && (
            <div className="nc-status">
              <span aria-hidden="true" />
              <span className="nc-long">{plural(snacks.length, 'snack')} in the fridge · {plural(sellers, 'trainee')} selling · {clock}</span>
              <span className="nc-short">{plural(snacks.length, 'snack')} · {sellers} selling</span>
            </div>
          )}
          <div className="nc-hero-actions">
            <Button size="lg" onClick={() => fridge.current?.scrollIntoView({ behavior: 'smooth' })}>Find something to eat</Button>
            <Button size="lg" variant="secondary" icon="plus" to="/listings/new">Sell a snack</Button>
          </div>
        </div>
      </section>

      <div className="nc-cravings" role="group" aria-label="Craving">
        <span>Craving</span>
        {CRAVINGS.map((c) => <FilterChip key={c.id} selected={craving === c.id} onClick={() => setCraving(c.id)}>{c.label}</FilterChip>)}
        <FilterChip selected={cheap} onClick={() => setCheap((v) => !v)}>Under ₹{CHEAP}</FilterChip>
      </div>

      <section className="nc-fridge" aria-label="The hostel fridge" ref={fridge}>
        <div className="nc-fridge-head">
          <div>
            <span className="nc-eyebrow">IN THE FRIDGE RIGHT NOW</span>
            <h2>The hostel fridge</h2>
            <p className="nc-long">{plural(snacks.length, 'snack')} from {plural(sellers, 'room')}, {mine ? 'nearest block first' : 'newest first'}. Tap + to add, pick up from their door.</p>
            <p className="nc-short">From {plural(sellers, 'room')} on campus · {mine ? 'nearest first' : 'newest first'}</p>
            <label className="nc-block">
              I’m in block
              <input inputMode="numeric" value={block} onChange={(e) => chooseBlock(e.target.value)} placeholder="—" aria-label="Your block number, to show the nearest snacks first" />
            </label>
          </div>
          <div className="nc-note"><span>NO OUTSIDE FOOD ALLOWED</span><em>(inside food is fine)</em></div>
        </div>

        <SectionBoundary name="fridge" context="listings">
          {load.status === 'loading' && <p className="nc-muted" aria-busy="true">Opening the fridge…</p>}
          {load.status === 'failed' && <InlineError error={load.error} context="listings" onRetry={load.reload} />}
          {load.status === 'ready' && !pool.length && (
            <p className="nc-muted">{snacks.length ? 'Nothing for that craving right now.' : 'The fridge is empty tonight.'} <Link to="/listings/new">Sell a snack</Link></p>
          )}
          {pool.length > 0 && (
            <>
              {craving === 'any' && <Shelf title="Just added" note={fresh.length ? 'In the last hour' : 'Newest first'} items={justAdded} userId={user?.id} cart={cart} />}
              {SHELVES.map((shelf) => {
                const items = byNearest(pool.filter((item) => shelf.slugs.includes(item.category)), mine);
                return items.length ? <Shelf key={shelf.id} {...shelf} items={items} userId={user?.id} cart={cart} slot={shelf.id === 'drinks'} /> : null;
              })}
              {pool.some((item) => item.category === 'other-packaged-food') && (
                <Shelf title="Everything else" items={byNearest(pool.filter((item) => item.category === 'other-packaged-food'), mine)} userId={user?.id} cart={cart} />
              )}
            </>
          )}
        </SectionBoundary>
      </section>

      <section className="nc-sell">
        <div>
          <h2>Got extra from home?</h2>
          <p>Put it in the fridge. One photo, one price, and people on your floor see it straight away.</p>
          <small>Sealed and within date only.</small>
        </div>
        <Button size="lg" variant="secondary" icon="camera" to="/listings/new">Sell a snack</Button>
      </section>

      <SectionBoundary name="food courts" context="generic"><FoodCourts /></SectionBoundary>

      <section className="nc-sign" aria-label="No food after 5 a.m.">
        <picture>
          <source media="(max-width: 639px)" srcSet="/night/sign-tall.webp" />
          <img src="/night/sign-wide.webp" alt="" loading="lazy" />
        </picture>
        <div aria-hidden="true"><span>NO FOOD AFTER 5</span><em>a.m.</em></div>
      </section>

      <div className="nc-foot" role="contentinfo">
        <span>InfyExchange · made by trainees, for trainees</span>
        <details>
          <summary>Safety tips</summary>
          <ul>
            <li>Buy only sealed packs that are within date.</li>
            <li>Meet in a shared space like the hostel lobby.</li>
            <li>Pay when you have the snack in your hand.</li>
          </ul>
        </details>
        <a href="/privacy.html">Report a problem</a>
      </div>

      {cart.length > 0 && (
        <div className="nc-cartbar">
          <div>
            <span>{plural(cart.length, 'item')} · {plural(pickups, 'pickup')}</span>
            <strong>{formatRupees(total)}</strong>
          </div>
          <Button size="lg" onClick={() => setDrawer(true)}>Review order</Button>
        </div>
      )}
      {drawer && <CartDrawer onClose={() => setDrawer(false)} />}
    </main>
  );
}
