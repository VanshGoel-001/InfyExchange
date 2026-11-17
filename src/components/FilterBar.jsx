import { useEffect, useRef, useState } from 'react';
import { Search, X } from 'lucide-react';
import { InlineError } from './Section';
import CategoryChips, { Chip } from './CategoryChips';
import { CONDITIONS, LISTING_TYPES, formatRupees } from '../utils/labels';
import { LIMITS } from '../utils/validate';

const PRICES = [
  { label: `Under ${formatRupees(500)}`, min: '', max: '500' },
  { label: `${formatRupees(500)} to ${formatRupees(2000)}`, min: '500', max: '2000' },
  { label: `Over ${formatRupees(2000)}`, min: '2000', max: '' },
];

const SORTS = [
  ['relevance', 'Best match'],
  ['newest', 'Newest'],
  ['price_asc', 'Price: low to high'],
  ['price_desc', 'Price: high to low'],
];

const FILTER_KEYS = ['search', 'category', 'listing_type', 'condition', 'pickup_area_id', 'block_no', 'min_price', 'max_price', 'sort'];

/**
 * Search, sort and filters for the listings page. Everything is on screen and takes effect on tap: there is no
 * "Filters" button to open and no "Show results" to press. The address bar holds the choices, so a filtered
 * page can be shared or reloaded.
 */
export default function FilterBar({ params, setParams, areaLoad, mine }) {
  const latest = useRef(params);
  latest.current = params;

  const searched = params.get('search') || '';
  const [text, setText] = useState(searched);
  const [block, setBlock] = useState(params.get('block_no') || '');

  useEffect(() => setText(searched), [searched]);
  useEffect(() => setBlock(params.get('block_no') || ''), [params.get('block_no')]);

  const set = (changes) => {
    const next = new URLSearchParams(latest.current);
    for (const [key, value] of Object.entries(changes)) {
      if (value === '' || value == null) next.delete(key);
      else next.set(key, value);
    }
    setParams(next);
  };

  // Typing searches by itself after a short pause; Enter searches at once.
  useEffect(() => {
    if (text.trim() === searched) return undefined;
    const timer = setTimeout(() => set({ search: text.trim() }), 450);
    return () => clearTimeout(timer);
  }, [text]);

  const get = (key) => params.get(key) || '';
  const toggle = (key, value) => set({ [key]: get(key) === String(value) ? '' : value });

  const category = get('category');

  const areas = areaLoad.data;
  const area = areas?.find((a) => String(a.id) === get('pickup_area_id'));
  const blockWrong = block !== '' && (Number(block) < LIMITS.block[0] || Number(block) > LIMITS.block[1]);
  const applyBlock = () => !blockWrong && block !== get('block_no') && set({ block_no: block });

  const sort = get('sort') || (searched ? 'relevance' : 'newest');
  const anything = FILTER_KEYS.some((key) => params.has(key));
  const clear = () => setParams(mine ? { scope: 'mine' } : {});

  return (
    <section className="filter-bar" aria-label="Search and filters">
      <form
        className="filter-search"
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          set({ search: text.trim() });
        }}
      >
        <Search aria-hidden="true" />
        <input
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder={mine ? 'Search your listings' : 'Search title, brand, description or place'}
          aria-label="Search listings"
        />
        {text && (
          <button type="button" className="filter-search-clear" aria-label="Clear search" onClick={() => { setText(''); set({ search: '' }); }}>
            <X aria-hidden="true" />
          </button>
        )}
      </form>

      {!mine && (
        <>
          <CategoryChips value={category} onChange={(slug) => set({ category: slug })} kind="LISTING" onlyWithItems />

          <div className="chip-groups" aria-label="More filters">
            <div className="chip-group">
            <span className="chip-label">Type</span>
            {LISTING_TYPES.map((type) => (
              <Chip key={type.value} selected={get('listing_type') === type.value} onClick={() => toggle('listing_type', type.value)}>{type.label}</Chip>
            ))}
            </div>
            <div className="chip-group">
            <span className="chip-label">Condition</span>
            {CONDITIONS.map((condition) => (
              <Chip key={condition.value} selected={get('condition') === condition.value} onClick={() => toggle('condition', condition.value)}>{condition.label}</Chip>
            ))}
            </div>
            <div className="chip-group">
            <span className="chip-label">Price</span>
            {PRICES.map((price) => {
              const selected = get('min_price') === price.min && get('max_price') === price.max;
              return (
                <Chip key={price.label} selected={selected} onClick={() => set(selected ? { min_price: '', max_price: '' } : { min_price: price.min, max_price: price.max })}>
                  {price.label}
                </Chip>
              );
            })}
            </div>
            <div className="chip-group">
            {areas?.length > 0 && <span className="chip-label">Pickup</span>}
            {areas?.map((place) => (
              <Chip
                key={place.id}
                selected={get('pickup_area_id') === String(place.id)}
                onClick={() => set(get('pickup_area_id') === String(place.id) ? { pickup_area_id: '', block_no: '' } : { pickup_area_id: place.id, block_no: '' })}
              >
                {place.name}
              </Chip>
            ))}
            {area?.has_blocks && (
              <input
                className="chip-input"
                inputMode="numeric"
                value={block}
                onChange={(event) => setBlock(event.target.value.replace(/\D/g, '').slice(0, 3))}
                onBlur={applyBlock}
                onKeyDown={(event) => event.key === 'Enter' && applyBlock()}
                placeholder="Block no."
                aria-label="Block number, 1 to 100"
                aria-invalid={blockWrong ? 'true' : undefined}
              />
            )}
            </div>
          </div>
          {blockWrong && <small className="field-error" role="alert">Block number must be between 1 and 100.</small>}
          {areaLoad.status === 'failed' && !areas && <InlineError error={areaLoad.error} context="generic" onRetry={areaLoad.reload} compact />}

          <div className="chip-row sort" role="group" aria-label="Sort">
            <span className="chip-label">Sort</span>
            {SORTS.filter(([value]) => value !== 'relevance' || searched).map(([value, label]) => (
              <Chip key={value} selected={sort === value} onClick={() => set({ sort: value === (searched ? 'relevance' : 'newest') ? '' : value })}>{label}</Chip>
            ))}
            {anything && <button type="button" className="filter-clear" onClick={clear}>Clear all</button>}
          </div>
        </>
      )}
    </section>
  );
}
