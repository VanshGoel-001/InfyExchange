import { useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, Search, X } from 'lucide-react';
import {
  categoryPath,
  iconOf,
  leavesFor,
  popularCategories,
  recentCategories,
  rememberCategory,
  searchCategories,
  suggestCategories,
  useCategories,
} from '../utils/categories';

/**
 * The full list of categories, opened only when the suggestions do not fit. Not a dropdown: a panel (a bottom
 * sheet on a phone) with a search box, the categories picked recently and the popular ones, then the main
 * categories, each opening its subcategories. Escape or the backdrop closes it.
 */
export function CategorySheet({ kind, onPick, onClose, title = 'Choose a category' }) {
  const tree = useCategories();
  const [query, setQuery] = useState('');
  const [main, setMain] = useState(null);
  const search = useRef(null);

  useEffect(() => {
    search.current?.focus();
    const onKey = (event) => event.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = '';
    };
  }, [onClose]);

  const pick = (category) => {
    rememberCategory(category.slug);
    onPick(category.slug);
  };

  const allowed = new Set(leavesFor(kind).map((category) => category.slug));
  const mains = tree.filter((group) => group.children.some((child) => allowed.has(child.slug)));
  const found = searchCategories(query, kind);
  const recent = recentCategories(kind);
  const popular = popularCategories(kind).filter((category) => !recent.some((used) => used.slug === category.slug));

  const Row = ({ category }) => (
    <button type="button" className="picker-row" onClick={() => pick(category)}>
      {iconOf(category.slug)}
      <span>
        {category.label}
        <small>{category.main.label}</small>
      </span>
    </button>
  );

  return (
    <div className="picker-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div className="picker" role="dialog" aria-modal="true" aria-label={title}>
        <div className="picker-head">
          <b>{title}</b>
          <button type="button" className="picker-close" aria-label="Close" onClick={onClose}><X aria-hidden="true" /></button>
        </div>
        <label className="picker-search">
          <Search aria-hidden="true" />
          <input
            ref={search}
            value={query}
            onChange={(event) => { setQuery(event.target.value); setMain(null); }}
            placeholder="Search categories, e.g. laptop"
            aria-label="Search categories"
          />
        </label>

        <div className="picker-body">
          {query.trim() ? (
            found.length ? (
              found.map((category) => <Row key={category.slug} category={category} />)
            ) : (
              <p className="picker-empty">Nothing matches “{query.trim()}”. Pick the closest main category below and choose its “Other” option.</p>
            )
          ) : main ? (
            <>
              <button type="button" className="picker-back" onClick={() => setMain(null)}>
                <ChevronLeft aria-hidden="true" /> All categories
              </button>
              <p className="picker-title">{main.label}</p>
              {main.children.filter((child) => allowed.has(child.slug)).map((child) => (
                <Row key={child.slug} category={{ ...child, main }} />
              ))}
            </>
          ) : (
            <>
              {recent.length > 0 && (
                <>
                  <p className="picker-title">Recently used</p>
                  <div className="chip-row wrap">
                    {recent.map((category) => (
                      <button type="button" className="chip" key={category.slug} onClick={() => pick(category)}>{category.label}</button>
                    ))}
                  </div>
                </>
              )}
              {popular.length > 0 && (
                <>
                  <p className="picker-title">Popular</p>
                  <div className="chip-row wrap">
                    {popular.map((category) => (
                      <button type="button" className="chip" key={category.slug} onClick={() => pick(category)}>{category.label}</button>
                    ))}
                  </div>
                </>
              )}
              <p className="picker-title">All categories</p>
            </>
          )}

          {!main && (!query.trim() || !found.length) &&
            mains.map((group) => (
              <button type="button" className="picker-row main" key={group.slug} onClick={() => { setQuery(''); setMain(group); }}>
                {iconOf(group.slug)}
                <span>{group.label}</span>
                <ChevronRight aria-hidden="true" className="picker-chevron" />
              </button>
            ))}
        </div>
      </div>
    </div>
  );
}

/**
 * The category field of the posting forms. While the title is typed it offers up to three categories that fit,
 * as one-tap chips; "Choose a category" opens the full list. Once chosen it reads "Electronics › Laptops".
 */
export default function CategoryPicker({ value, onChange, kind, title, error }) {
  useCategories();
  const [open, setOpen] = useState(false);
  const suggestions = value ? [] : suggestCategories(title, kind);

  const choose = (slug) => {
    rememberCategory(slug);
    onChange(slug);
    setOpen(false);
  };

  return (
    <div className={`form-field category-field${error ? ' has-error' : ''}`}>
      <span className="field-label">Category<abbr title="required" aria-hidden="true"> *</abbr></span>

      {value ? (
        <div className="category-chosen">
          <span className="chip selected">{iconOf(value)} {categoryPath(value)}</span>
          <button type="button" className="link-button" onClick={() => setOpen(true)}>Change</button>
        </div>
      ) : (
        <>
          {suggestions.length > 0 && (
            <div className="chip-row wrap" role="group" aria-label="Suggested categories">
              {suggestions.map((category) => (
                <button type="button" className="chip" key={category.slug} onClick={() => choose(category.slug)}>
                  {iconOf(category.slug)} {category.label} <small>{category.main.label}</small>
                </button>
              ))}
            </div>
          )}
          <button type="button" className="outline category-open" name="category" onClick={() => setOpen(true)}>
            {suggestions.length > 0 ? 'Something else' : 'Choose a category'}
          </button>
        </>
      )}

      {error ? (
        <small className="field-error" role="alert">{error}</small>
      ) : (
        !value && <small className="field-hint">{suggestions.length > 0 ? 'Suggested from the name you typed. Tap one.' : 'Type the name above and we will suggest one.'}</small>
      )}

      {open && <CategorySheet kind={kind} onPick={choose} onClose={() => setOpen(false)} />}
    </div>
  );
}
