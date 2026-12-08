import { useEffect, useRef, useState } from 'react';
import { Navigate, useSearchParams } from 'react-router-dom';
import OfferSheet from '../components/OfferSheet';
import RequestCard from '../components/RequestCard';
import { InlineError, SectionBoundary } from '../components/Section';
import { Button, EmptyState, FilterChip, Icon, TypeTabs } from '../components/ui/index.js';
import { api, safe } from '../services/api';
import { findCategory, useCategories } from '../utils/categories';

const emptyFilters = { search: '', category: '', need_type: '', location: '' };
const TYPES = [
  { id: 'ALL', label: 'All' },
  { id: 'BUY', label: 'Buy', icon: 'tag' },
  { id: 'RENT', label: 'Rent', icon: 'repeat' },
  { id: 'BORROW', label: 'Borrow', icon: 'hand' },
];

export default function NeedsPage() {
  const [params] = useSearchParams();
  const tree = useCategories();
  // null until the first real answer: an empty list is a real answer, a failed request is not.
  const [items, setItems] = useState(null);
  const [filters, setFilters] = useState(emptyFilters);
  const [loading, setLoading] = useState(true);
  const [failure, setFailure] = useState(null);
  const [applied, setApplied] = useState(false);
  const [offering, setOffering] = useState(null);
  const [notice, setNotice] = useState('');

  // Only the newest request may update the screen: a slow answer to an earlier search must not overwrite it.
  const latest = useRef(0);

  const load = async (next) => {
    const ticket = ++latest.current;
    setLoading(true);
    const query = Object.fromEntries(Object.entries(next).filter(([, value]) => value));
    const result = await safe(api.needs({ limit: 100, ...query }));
    if (ticket !== latest.current || result.aborted) return;
    setLoading(false);
    if (!result.ok) {
      // Keep whatever was on screen and say so; never turn a failure into "no requests".
      setFailure(result.error);
      return;
    }
    setFailure(null);
    setItems(result.data);
    setApplied(Object.keys(query).length > 0);
  };

  // Choosing a chip or tab searches at once; typing searches after a short pause. Nothing to press.
  const typing = useRef(false);
  useEffect(() => {
    if (!typing.current) {
      load(filters);
      return undefined;
    }
    const timer = setTimeout(() => load(filters), 450);
    return () => clearTimeout(timer);
  }, [filters]);

  const choose = (changes) => {
    typing.current = false;
    setFilters((current) => ({ ...current, ...changes }));
  };
  const typed = (changes) => {
    typing.current = true;
    setFilters((current) => ({ ...current, ...changes }));
  };
  const clear = () => choose(emptyFilters);

  // The old "only mine" view of this page lives on My requests.
  if (params.get('scope') === 'mine') return <Navigate to="/me/requests" replace />;

  const filtered = Object.values(filters).some(Boolean);
  const forNeeds = (child) => child.applies_to !== 'LISTING';
  const mains = tree.filter((main) => main.children.some(forNeeds));
  const chosen = findCategory(filters.category);
  const openMain = mains.find((main) => main.slug === (chosen?.main?.slug ?? chosen?.slug));

  return (
    <main className="rq">
      <div className="br-head">
        <div>
          <h1>Trainees are looking for</h1>
          <p>Have one of these? Offer it from your listings.</p>
        </div>
        <TypeTabs className="br-types" label="Kind of request" options={TYPES} value={filters.need_type || 'ALL'} onChange={(id) => choose({ need_type: id === 'ALL' ? '' : id })} />
      </div>

      <div className="rq-filters">
        <label className="rq-search">
          <Icon name="search" />
          <span className="visually-hidden">Search requests</span>
          <input type="search" value={filters.search} onChange={(e) => typed({ search: e.target.value })} placeholder="Search requests" />
        </label>
        {mains.map((main) => (
          <FilterChip key={main.slug} selected={openMain?.slug === main.slug} onClick={() => choose({ category: openMain?.slug === main.slug ? '' : main.slug })}>
            {main.label}
          </FilterChip>
        ))}
        <label className="rq-search rq-place">
          <Icon name="pin" />
          <span className="visually-hidden">Pickup place</span>
          <input value={filters.location} onChange={(e) => typed({ location: e.target.value })} placeholder="Pickup place, e.g. ECC" />
        </label>
        {filtered && <Button variant="tertiary" onClick={clear}>Clear all</Button>}
      </div>

      {openMain && (
        <div className="rq-filters rq-sub" role="group" aria-label={`Kinds of ${openMain.label}`}>
          {openMain.children.filter(forNeeds).map((child) => (
            <FilterChip key={child.slug} selected={filters.category === child.slug} onClick={() => choose({ category: filters.category === child.slug ? openMain.slug : child.slug })}>
              {child.label}
            </FilterChip>
          ))}
        </div>
      )}

      {notice && <p role="status" className="rq-notice">{notice}</p>}

      <p className="br-count-line" role="status" aria-live="polite">
        {items === null ? 'Requests' : `${items.length}${items.length === 100 ? '+' : ''} ${items.length === 1 ? 'request' : 'requests'}`}
        {loading && items !== null && <span className="br-updating">Updating</span>}
      </p>

      <SectionBoundary name="requests list" context="needs">
        {failure && <InlineError error={failure} context={filters.search ? 'search' : 'needs'} onRetry={() => load(filters)} />}
        {items === null && loading && (
          <div className="rq-grid" aria-busy="true" aria-label="Loading requests">
            {Array.from({ length: 6 }, (_, i) => <div key={i} className="br-skeleton rq-skeleton" aria-hidden="true"><span /><span /><span /></div>)}
          </div>
        )}
        {items !== null && items.length > 0 && (
          <div className={`rq-grid${loading ? ' is-loading' : ''}`} aria-busy={loading}>
            {items.map((need) => <RequestCard key={need.id} need={need} onOffer={(n) => { setNotice(''); setOffering(n); }} />)}
          </div>
        )}
      </SectionBoundary>

      {items !== null && !loading && !items.length && !failure && (
        <div className="br-empty">
          {applied ? (
            <EmptyState title="Nothing matches those filters" action={<Button variant="secondary" onClick={clear}>Clear filters</Button>} />
          ) : (
            <EmptyState icon="megaphone" title="No one has asked for anything yet" action={<Button to="/needs/new">Post a request</Button>} />
          )}
        </div>
      )}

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
