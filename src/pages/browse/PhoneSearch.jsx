import { useEffect, useState } from 'react';
import { Icon } from '../../components/ui/index.js';

/** Phones only: Browse has its own search bar with the Filters button, in place of the top bar. */
export default function PhoneSearch({ searched, count, onSearch, onFilters }) {
  const [text, setText] = useState(searched);
  // Leave the box alone when it already says the same, or a typed space would be removed.
  useEffect(() => setText((now) => (now.trim() === searched ? now : searched)), [searched]);

  // Typing searches by itself after a short pause; Enter searches at once.
  useEffect(() => {
    if (text.trim() === searched) return undefined;
    const timer = setTimeout(() => onSearch(text.trim()), 450);
    return () => clearTimeout(timer);
  }, [text]);

  return (
    <div className="br-phonebar">
      <form role="search" onSubmit={(e) => { e.preventDefault(); onSearch(text.trim()); }}>
        <Icon name="search" />
        <label htmlFor="br-phone-q" className="visually-hidden">Search listings</label>
        <input id="br-phone-q" type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="Search listings" enterKeyHint="search" />
      </form>
      <button type="button" aria-label={count ? `Filters, ${count} active` : 'Filters'} onClick={onFilters}>
        <Icon name="sliders" />
        {count > 0 && <span className="br-badge">{count}</span>}
      </button>
    </div>
  );
}
