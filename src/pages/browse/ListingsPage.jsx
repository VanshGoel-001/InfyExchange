import { useEffect, useRef, useState } from 'react';
import { Navigate, useSearchParams } from 'react-router-dom';
import { InlineError, SectionBoundary } from '../../components/Section';
import ListingTile from '../../components/ListingTile';
import { Button, EmptyState, Icon, TypeTabs } from '../../components/ui/index.js';
import { useLoad } from '../../hooks/useLoad';
import { useMediaQuery } from '../../hooks/useMediaQuery';
import { api, safe } from '../../services/api';
import CardSkeletons from './CardSkeletons';
import FilterSheet from './FilterSheet';
import PhoneSearch from './PhoneSearch';
import Filters from './Filters';
import { activeFilters, filtersOf, usableFacets, withChanges } from './filterState';

const PAGE = 24;
const RAIL_KEY = 'infy_filter_rail';
const TYPES = [
  { id: 'ALL', label: 'All' },
  { id: 'SELL', label: 'Sell', icon: 'tag' },
  { id: 'RENT', label: 'Rent', icon: 'repeat' },
  { id: 'LEND', label: 'Lend', icon: 'hand' },
  { id: 'GIVEAWAY', label: 'Give away', icon: 'gift' },
];
const SORTS = [
  ['relevance', 'Best match'],
  ['newest', 'Newest'],
  ['price_asc', 'Price: low to high'],
  ['price_desc', 'Price: high to low'],
];

const railWasOpen = () => {
  try {
    return localStorage.getItem(RAIL_KEY) !== '0';
  } catch {
    return true;
  }
};

export default function ListingsPage() {
  const [params, setParams] = useSearchParams();
  const desktop = useMediaQuery('(min-width: 1024px)');
  const [rail, setRail] = useState(railWasOpen);
  const [sheet, setSheet] = useState(false);
  // items stays null until the first real answer: an empty list is an answer, a failed request is not.
  const [page, setPage] = useState({ items: null, total: null, more: false });
  const [loading, setLoading] = useState(true);
  const [failure, setFailure] = useState(null);
  const areaLoad = useLoad(() => api.pickupAreas(), []);
  const filters = filtersOf(params);
  const filterKey = new URLSearchParams(filters).toString();
  const facetLoad = useLoad(() => api.listingFacets(filters), [filterKey]);
  const facets = usableFacets(facetLoad);
  const sortParam = params.get('sort') || '';

  // Only the newest request may update the screen.
  const latest = useRef(0);

  const load = async (skip = 0) => {
    const ticket = ++latest.current;
    setLoading(true);
    const query = { ...filters, ...(sortParam ? { sort: sortParam } : {}), limit: PAGE, ...(skip ? { skip } : {}) };
    const result = await safe(api.listingsPage(query));
    if (ticket !== latest.current || result.aborted) return;
    setLoading(false);
    if (!result.ok) {
      // Keep what is on screen and say so; never turn a failure into "no listings".
      setFailure(result.error);
      return;
    }
    setFailure(null);
    const { items, total } = result.data;
    setPage((current) => {
      const all = skip ? [...current.items, ...items] : items;
      return { items: all, total, more: total === null ? items.length === PAGE : all.length < total };
    });
  };

  useEffect(() => {
    load();
  }, [filterKey, sortParam]);

  // Delayed controls (search, price) call this later, so it reads the address as it is then.
  const live = useRef(params);
  live.current = params;
  const set = (changes, options) => setParams(withChanges(live.current, changes), options);
  const clear = () => setParams(sortParam ? { sort: sortParam } : {});
  const setType = (id) => set({ listing_type: id === 'ALL' ? '' : id, ...(['LEND', 'GIVEAWAY'].includes(id) ? { min_price: '', max_price: '' } : {}) });
  const toggleRail = () => {
    setRail((open) => {
      try {
        localStorage.setItem(RAIL_KEY, open ? '0' : '1');
      } catch {
        // Remembering is a convenience only.
      }
      return !open;
    });
  };

  // The old "only mine" view of this page now lives on My listings.
  if (params.get('scope') === 'mine') return <Navigate to="/my-listings" replace />;

  const searched = params.get('search') || '';
  const sort = sortParam || (searched ? 'relevance' : 'newest');
  const actives = activeFilters(params, areaLoad.data);
  const { items, total, more } = page;
  const typeCount = (id) => {
    if (!facets) return '';
    const counts = facets.listing_types;
    return ` ${id === 'ALL' ? Object.values(counts).reduce((a, b) => a + b, 0) : counts[id] ?? 0}`;
  };
  const shown = total ?? items?.length ?? 0;
  const resultText = items === null ? 'Listings' : `${shown}${total === null && more ? '+' : ''} ${shown === 1 ? 'listing' : 'listings'}`;
  const showRail = desktop && rail;

  const sorts = SORTS.filter(([value]) => value !== 'relevance' || searched).map(([value, label]) => [value, label, value === (searched ? 'relevance' : 'newest')]);

  return (
    <main className="br">
      <PhoneSearch searched={searched} count={actives.length} onSearch={(q) => set({ search: q }, { replace: true })} onFilters={() => setSheet(true)} />
      <div className="br-head">
        <div>
          <h1>Browse listings</h1>
          <p>From trainees on the Mysore campus.</p>
        </div>
        <TypeTabs className="br-types" options={TYPES.map((t) => ({ ...t, label: `${t.label}${typeCount(t.id)}` }))} value={params.get('listing_type') || 'ALL'} onChange={setType} />
      </div>

      <div className="br-body">
        {showRail && (
          <aside className="br-rail" aria-label="Filters">
            <div className="br-rail-head">
              <h2><Icon name="sliders" />Filters</h2>
              <button type="button" aria-label="Hide filters" aria-expanded="true" onClick={toggleRail}><Icon name="panel" /></button>
            </div>
            <SectionBoundary name="filters" context="generic">
              <Filters params={params} set={set} areaLoad={areaLoad} facets={facets} />
            </SectionBoundary>
          </aside>
        )}

        <div className="br-results">
          <div className="br-toolbar">
            {!showRail && (
              <button type="button" className="br-filter-btn" aria-expanded={desktop ? false : sheet} onClick={desktop ? toggleRail : () => setSheet(true)}>
                <Icon name="sliders" size={16} />Filters
                {actives.length > 0 && <span className="br-badge">{actives.length}</span>}
              </button>
            )}
            <p className="br-count-line" role="status" aria-live="polite">
              {resultText}
              {loading && items !== null && <span className="br-updating">Updating</span>}
            </p>
            <div className="br-sort" role="group" aria-label="Sort">
              <span>Sort</span>
              {SORTS.filter(([value]) => value !== 'relevance' || searched).map(([value, label]) => (
                <button key={value} type="button" aria-pressed={sort === value} onClick={() => set({ sort: value === (searched ? 'relevance' : 'newest') ? '' : value })}>{label}</button>
              ))}
            </div>
          </div>

          {actives.length > 0 && (
            <div className="br-actives">
              {actives.map((active) => (
                <button key={active.label} type="button" aria-label={`Remove filter ${active.label}`} onClick={() => set(active.changes)}>
                  {active.label}<Icon name="x" size={16} />
                </button>
              ))}
              <button type="button" className="br-clear" onClick={clear}>Clear all</button>
            </div>
          )}

          <SectionBoundary name="listings list" context="listings">
            {failure && <InlineError error={failure} context={searched ? 'search' : 'listings'} onRetry={() => load()} />}
            {items === null && loading && <CardSkeletons />}
            {items !== null && items.length > 0 && (
              <div className={`br-grid${loading ? ' is-loading' : ''}`} aria-busy={loading}>
                {items.map((item) => <ListingTile key={item.id} item={item} />)}
              </div>
            )}
          </SectionBoundary>

          {items !== null && !loading && !failure && more && (
            <div className="br-more">
              <Button variant="secondary" onClick={() => load(items.length)}>Load more</Button>
              {total !== null && <span>{items.length} of {total} shown</span>}
            </div>
          )}

          {items !== null && !loading && !failure && items.length === 0 && (
            <div className="br-empty">
              {actives.length > 0 ? (
                <EmptyState
                  title="Nothing matches these filters"
                  action={(
                    <div className="br-empty-actions">
                      <Button variant="secondary" onClick={clear}>Clear filters</Button>
                      <Button to={`/needs/new${searched ? `?title=${encodeURIComponent(searched)}` : ''}`}>Post a request</Button>
                    </div>
                  )}
                >
                  Try a wider price range, or post a request so trainees who have it can offer it to you.
                </EmptyState>
              ) : (
                <EmptyState title="No listings have been posted yet" action={<Button to="/listings/new">Post a listing</Button>}>
                  Be the first to share something with your batch.
                </EmptyState>
              )}
            </div>
          )}
        </div>
      </div>

      {sheet && !desktop && (
        <FilterSheet params={params} areaLoad={areaLoad} sorts={sorts} onClose={() => setSheet(false)} onApply={(next) => { setSheet(false); setParams(next); }} />
      )}
    </main>
  );
}
