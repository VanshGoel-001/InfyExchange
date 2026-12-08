import { useEffect, useState } from 'react';
import { InlineError } from '../../components/Section';
import { FilterChip, Icon } from '../../components/ui/index.js';
import { findCategory, useCategories } from '../../utils/categories';
import { CONDITIONS } from '../../utils/labels';
import { LIMITS } from '../../utils/validate';
import PriceSlider from './PriceSlider';
import { PRICE_MAX, priceText } from './filterState';

function Group({ title, aside, chips, children }) {
  if (chips) {
    return (
      <div className="br-chipgroup">
        <h3>{title}{aside && <output>{aside}</output>}</h3>
        {children}
      </div>
    );
  }
  return (
    <details className="br-group" open>
      <summary>{title}<Icon name="down" size={16} /></summary>
      {children}
    </details>
  );
}

// One value of a filter. `count` is how many listings it would give; a value that would give none is disabled,
// except when it is the chosen one, so it can always be cleared. With no counts, nothing is disabled.
function Facet({ label, count, checked, onChange, nested, chips }) {
  const off = count === 0 && !checked;
  if (chips) {
    return (
      <FilterChip selected={checked} disabled={off} onClick={onChange}>
        {label}{count !== undefined ? ` ${count}` : ''}
      </FilterChip>
    );
  }
  return (
    <label className={`br-facet${nested ? ' is-nested' : ''}`} data-off={off}>
      <input type="checkbox" checked={checked} disabled={off} onChange={onChange} />
      <span>{label}</span>
      {count !== undefined && <span className="br-count">{count}</span>}
    </label>
  );
}

/** The filter groups, shared by the desktop rail and the phone sheet. `set` takes { param: value }. */
export default function Filters({ params, set, areaLoad, facets, chips = false }) {
  const tree = useCategories();
  const get = (key) => params.get(key) || '';
  const category = get('category');
  const chosen = findCategory(category);
  const openMain = chosen?.main?.slug ?? chosen?.slug ?? null;

  const countOf = (group, key) => (facets ? facets[group][key] ?? 0 : undefined);
  const mainCount = (main) => (facets ? main.children.reduce((sum, child) => sum + (facets.categories[child.slug] ?? 0), 0) : undefined);

  const paid = !['LEND', 'GIVEAWAY'].includes(get('listing_type'));
  const min = Number(get('min_price') || 0);
  const max = Math.min(Number(get('max_price') || PRICE_MAX), PRICE_MAX);

  const areas = areaLoad.data;
  const area = areas?.find((a) => String(a.id) === get('pickup_area_id'));
  const blockParam = get('block_no');
  const [block, setBlock] = useState(blockParam);
  useEffect(() => setBlock(blockParam), [blockParam]);
  const blockWrong = block !== '' && (Number(block) < LIMITS.block[0] || Number(block) > LIMITS.block[1]);
  const applyBlock = () => !blockWrong && block !== blockParam && set({ block_no: block });

  return (
    <>
      <Group title="Price" chips={chips} aside={paid ? `${priceText(min)} to ${priceText(max)}` : ''}>
        {paid ? (
          <PriceSlider
            delay={chips ? 0 : 300}
            min={min}
            max={max}
            histogram={facets?.price_histogram}
            onApply={(low, high) => set({ min_price: low > 0 ? low : '', max_price: high < PRICE_MAX ? high : '' })}
          />
        ) : (
          <p className="br-free">Lend and give-away items are free.</p>
        )}
      </Group>

      <Group title="Category" chips={chips}>
        <div className={chips ? 'br-chips' : undefined}>
          {tree.map((main) => (
            <div key={main.slug} style={chips ? { display: 'contents' } : undefined}>
              <Facet chips={chips} label={main.label} count={mainCount(main)} checked={category === main.slug} onChange={() => set({ category: category === main.slug ? '' : main.slug })} />
              {openMain === main.slug && main.children.filter((child) => child.applies_to !== 'NEED').map((child) => (
                <Facet chips={chips} key={child.slug} nested label={child.label} count={countOf('categories', child.slug)} checked={category === child.slug} onChange={() => set({ category: category === child.slug ? main.slug : child.slug })} />
              ))}
            </div>
          ))}
        </div>
      </Group>

      <Group title="Condition" chips={chips}>
        <div className={chips ? 'br-chips' : undefined}>
          {CONDITIONS.map((c) => (
            <Facet chips={chips} key={c.value} label={c.label} count={countOf('conditions', c.value)} checked={get('condition') === c.value} onChange={() => set({ condition: get('condition') === c.value ? '' : c.value })} />
          ))}
        </div>
      </Group>

      <Group title="Pickup area" chips={chips}>
        <div className={chips ? 'br-chips' : undefined}>
          {areas?.map((place) => {
            const selected = get('pickup_area_id') === String(place.id);
            return (
              <Facet chips={chips} key={place.id} label={place.name} count={countOf('pickup_areas', String(place.id))} checked={selected} onChange={() => set({ pickup_area_id: selected ? '' : place.id, block_no: '' })} />
            );
          })}
        </div>
        {areaLoad.status === 'failed' && !areas && <InlineError error={areaLoad.error} context="generic" onRetry={areaLoad.reload} compact />}
        {area?.has_blocks && (
          <label className="br-block">
            <span>Block number</span>
            <input
              inputMode="numeric"
              value={block}
              placeholder="1 to 100"
              aria-invalid={blockWrong ? 'true' : undefined}
              onChange={(e) => setBlock(e.target.value.replace(/\D/g, '').slice(0, 3))}
              onBlur={applyBlock}
              onKeyDown={(e) => e.key === 'Enter' && applyBlock()}
            />
            {blockWrong && <small role="alert">Block number must be between 1 and 100.</small>}
          </label>
        )}
      </Group>
    </>
  );
}
