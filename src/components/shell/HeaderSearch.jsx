import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Icon } from '../ui/index.js';

// Inline on desktop; below 1024px it hides behind an icon and opens as a row under the bar.
export default function HeaderSearch() {
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const [text, setText] = useState('');
  const [open, setOpen] = useState(false);
  const input = useRef(null);
  // Read when a delayed search fires, so a filter chosen in the meantime is not undone.
  const live = useRef(search);
  live.current = search;

  const onBrowse = pathname === '/listings';
  const searched = onBrowse ? new URLSearchParams(search).get('search') || '' : '';

  // Show the current search on Browse; clear it elsewhere. Leave the box alone when it already says the same,
  // or a space typed before the next word would be removed.
  useEffect(() => setText((now) => (now.trim() === searched ? now : searched)), [searched, pathname]);
  useEffect(() => setOpen(false), [pathname]);

  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  // On Browse the other filters stay; from any other page the search starts fresh.
  const go = (q, options) => {
    const next = new URLSearchParams(onBrowse ? live.current : '');
    if (q) next.set('search', q);
    else next.delete('search');
    const query = next.toString();
    navigate(`/listings${query ? `?${query}` : ''}`, options);
  };

  // On Browse, typing searches by itself after a short pause; Enter searches at once.
  useEffect(() => {
    if (!onBrowse || text.trim() === searched) return undefined;
    const timer = setTimeout(() => go(text.trim(), { replace: true }), 450);
    return () => clearTimeout(timer);
  }, [text]);

  const submit = (event) => {
    event.preventDefault();
    go(text.trim());
  };

  return (
    <>
      <button type="button" className="ix-icon-btn ix-search-toggle" aria-label="Search listings" aria-expanded={open} aria-controls="ix-search" onClick={() => setOpen((v) => !v)}>
        <Icon name={open ? 'x' : 'search'} size={20} />
      </button>
      <form id="ix-search" role="search" className={`ix-search${open ? ' is-open' : ''}`} onSubmit={submit} onKeyDown={(e) => e.key === 'Escape' && setOpen(false)}>
        <Icon name="search" size={20} />
        <label htmlFor="ix-search-q" className="visually-hidden">Search listings</label>
        <input ref={input} id="ix-search-q" type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="Search listings" enterKeyHint="search" />
      </form>
    </>
  );
}
