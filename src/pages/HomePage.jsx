import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import ListingTile from '../components/ListingTile';
import OfferSheet from '../components/OfferSheet';
import RequestCard from '../components/RequestCard';
import { InlineError, SectionBoundary } from '../components/Section';
import { Button, Icon, ListingCard } from '../components/ui/index.js';
import { useLoad } from '../hooks/useLoad';
import { api } from '../services/api';
import { cardProps } from '../utils/listingView';
import { SNACK_SLUGS } from '../utils/night';
import CardSkeletons from './browse/CardSkeletons';
import { usableFacets } from './browse/filterState';

const POPULAR = [
  ['Calculators', 'calculator'],
  ['Cycles', 'cycle'],
  ['Formal wear', 'formal'],
  ['Books', 'book'],
];

// Sell comes first and opens the posting form; the others open Browse filtered by type (Borrow lives in Browse's type filter).
const TILES = [
  { to: '/listings/new', tone: 'lend', icon: 'plus', title: 'Sell', text: 'Post something you no longer need, in three quick steps.' },
  { type: 'SELL', tone: 'sale', icon: 'tag', title: 'Buy', text: 'Pre-owned gear from trainees leaving campus.' },
  { type: 'RENT', tone: 'rent', icon: 'repeat', title: 'Rent', text: 'Pay by the day, week or month. Give it back after.' },
  { type: 'GIVEAWAY', tone: 'free', icon: 'gift', title: 'Pick up free', text: 'Things trainees are giving away. First come.' },
];

const STEPS = [
  ['List it or ask for it', 'Post an item with photos, or post a request for something you need.'],
  ['Accept an enquiry', 'Trainees enquire or offer. You choose who to go ahead with.'],
  ['Chat and share contact', 'Phone and email unlock only after you accept.'],
  ['Close the deal', 'Mark it closed, and returned for rentals and loans.'],
];

// "Up late?" only appears when there really are snacks listed.
function NightBanner() {
  const facets = usableFacets(useLoad(() => api.listingFacets({}), []));
  const snacks = facets ? SNACK_SLUGS.reduce((sum, slug) => sum + (facets.categories[slug] ?? 0), 0) : 0;
  if (!snacks) return null;
  return (
    <div className="hm-wrap hm-night-wrap">
      <Link className="hm-night" to="/night">
        <span className="hm-dot" aria-hidden="true" />
        <span className="hm-night-text"><strong>Up late? </strong>{snacks} {snacks === 1 ? 'snack is' : 'snacks are'} in the hostel fridge.</span>
        <span className="hm-night-go">Open night cravings</span>
        <Icon name="right" className="hm-night-chev" />
      </Link>
    </div>
  );
}

export default function HomePage() {
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [offering, setOffering] = useState(null);
  const [notice, setNotice] = useState('');
  const latest = useLoad(() => api.listings({ limit: 4 }), []);
  const needs = useLoad(() => api.needs({ limit: 3 }), []);
  const pinned = useLoad(() => api.pinnedListings(), []);
  const listings = Array.isArray(latest.data) ? latest.data : [];
  const pins = Array.isArray(pinned.data) ? pinned.data : [];
  // The two tilted cards beside the headline: listings an admin pinned first, then real recent ones (photos first)
  // for any free slot. Never made-up ones.
  const recent = listings.filter((item) => !pins.some((pin) => pin.id === item.id)).sort((a, b) => Boolean(b.image_url) - Boolean(a.image_url));
  const showcase = [...pins, ...recent].slice(0, 2);

  const go = (event) => {
    event.preventDefault();
    const q = search.trim();
    navigate(`/listings${q ? `?search=${encodeURIComponent(q)}` : ''}`);
  };

  return (
    <main className="hm">
      <NightBanner />

      <section className="hm-wrap hm-hero">
        <div className="hm-hero-text">
          <span className="hm-eyebrow">Infosys Mysore trainee marketplace</span>
          <h1>Everything your batch needs is a hostel away.</h1>
          <p>Buy, rent, borrow or pick up for free from trainees on campus. Post what you need and let them come to you.</p>
          <form role="search" className="hm-search" onSubmit={go}>
            <Icon name="search" />
            <label htmlFor="hm-q" className="visually-hidden">Search listings</label>
            <input id="hm-q" type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Try calculator, cycle, mattress" enterKeyHint="search" />
            <button type="submit">Search</button>
          </form>
          <div className="hm-popular">
            <span>Popular:</span>
            {POPULAR.map(([label, term]) => <Link key={label} to={`/listings?search=${term}`}>{label}</Link>)}
          </div>
        </div>
        <div className="hm-collage" aria-hidden="true">
          <div className="hm-collage-bg" />
          {showcase.map((item, i) => (
            <div key={item.id} className={`hm-float hm-float-${i + 1}`}>
              <ListingCard {...cardProps(item)} to={undefined} note={undefined} />
            </div>
          ))}
        </div>
      </section>

      <section className="hm-wrap hm-section" aria-labelledby="hm-types">
        <h2 id="hm-types">What do you want to do?</h2>
        <div className="hm-tiles">
          {TILES.map((tile) => (
            <Link key={tile.title} to={tile.to ?? `/listings?listing_type=${tile.type}`} className="hm-tile">
              <span className={`hm-tile-icon is-${tile.tone}`}><Icon name={tile.icon} /></span>
              <b>{tile.title}</b>
              <span className="hm-tile-text">{tile.text}</span>
            </Link>
          ))}
        </div>
      </section>

      <section className="hm-wrap hm-section" aria-labelledby="hm-fresh">
        <div className="hm-head">
          <h2 id="hm-fresh">Fresh on campus</h2>
          <Link to="/listings">See all listings</Link>
        </div>
        <SectionBoundary name="latest listings" context="listings">
          {latest.status === 'loading' && <CardSkeletons count={4} />}
          {latest.status === 'failed' && <InlineError error={latest.error} context="listings" onRetry={latest.reload} />}
          {listings.length > 0 && <div className="br-grid hm-grid">{listings.map((item) => <ListingTile key={item.id} item={item} />)}</div>}
          {latest.status === 'ready' && !listings.length && (
            <p className="hm-empty">No listings yet. Be the first to post one. <Button variant="secondary" to="/listings/new">Post a listing</Button></p>
          )}
        </SectionBoundary>
      </section>

      <section className="hm-band" aria-labelledby="hm-needs">
        <div className="hm-wrap">
          <div className="hm-head">
            <div>
              <h2 id="hm-needs">Trainees are looking for</h2>
              <p>Have one of these? Offer it from your listings in two taps.</p>
            </div>
            <Link to="/needs">See all requests</Link>
          </div>
          {notice && <p role="status" className="rq-notice">{notice}</p>}
          <SectionBoundary name="open requests" context="needs">
            {needs.status === 'failed' && <InlineError error={needs.error} context="needs" onRetry={needs.reload} />}
            {Array.isArray(needs.data) && needs.data.length > 0 && (
              <div className="rq-grid">
                {needs.data.map((need) => <RequestCard key={need.id} need={need} compact onOffer={(n) => { setNotice(''); setOffering(n); }} />)}
              </div>
            )}
            {needs.status === 'ready' && !needs.data.length && (
              <p className="hm-empty">No one has asked for anything yet. <Button variant="secondary" to="/needs/new">Post a request</Button></p>
            )}
          </SectionBoundary>
        </div>
      </section>

      <section className="hm-wrap hm-section hm-how" aria-labelledby="hm-how">
        <h2 id="hm-how">From listing to hand-over</h2>
        <ol>
          {STEPS.map(([title, text], i) => (
            <li key={title}>
              <span>{String(i + 1).padStart(2, '0')}</span>
              <b>{title}</b>
              <p>{text}</p>
            </li>
          ))}
        </ol>
      </section>

      {offering && (
        <OfferSheet
          need={offering}
          onClose={() => setOffering(null)}
          onDone={() => {
            setNotice(`Your offer for “${offering.title}” was sent. You will be told when they answer.`);
            setOffering(null);
          }}
        />
      )}
    </main>
  );
}
