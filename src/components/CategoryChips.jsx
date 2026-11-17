import { iconOf, mainOf, useCategories } from '../utils/categories';

/** One tappable filter. Pressed again, it switches itself off. */
export function Chip({ selected, onClick, children }) {
  return (
    <button type="button" className={`chip${selected ? ' selected' : ''}`} aria-pressed={selected} onClick={onClick}>
      {children}
    </button>
  );
}

/**
 * Browse by category like a store: a row of main categories ("aisles"); choosing one shows its subcategories
 * ("shelves") in a second row. `kind` ("LISTING" or "NEED") hides categories that do not apply. With
 * `onlyWithItems`, shelves with nothing on them are left out (the counts are listing counts).
 */
export default function CategoryChips({ value, onChange, kind, onlyWithItems = false }) {
  const tree = useCategories();
  const active = value ? mainOf(value) : null;
  const fits = (child) => child.applies_to === 'BOTH' || child.applies_to === kind;
  const counted = onlyWithItems && tree.some((main) => main.listing_count > 0);

  const mains = tree.filter((main) => main.children.some(fits));
  const shelves = active
    ? active.children.filter((child) => fits(child) && (!counted || child.listing_count > 0 || child.slug === value))
    : [];

  return (
    <>
      <div className="chip-row" role="group" aria-label="Category">
        <Chip selected={!value} onClick={() => onChange('')}>All</Chip>
        {mains.map((main) => (
          <Chip key={main.slug} selected={active?.slug === main.slug} onClick={() => onChange(active?.slug === main.slug && value === main.slug ? '' : main.slug)}>
            {iconOf(main.slug)} {main.label}
          </Chip>
        ))}
      </div>

      {active && shelves.length > 0 && (
        <div className="chip-row sub" role="group" aria-label={`${active.label} types`}>
          <Chip selected={value === active.slug} onClick={() => onChange(active.slug)}>All {active.label.toLowerCase()}</Chip>
          {shelves.map((child) => (
            <Chip key={child.slug} selected={value === child.slug} onClick={() => onChange(child.slug)}>
              {child.label}
              {onlyWithItems && child.listing_count > 0 && <small>{child.listing_count}</small>}
            </Chip>
          ))}
        </div>
      )}
    </>
  );
}
