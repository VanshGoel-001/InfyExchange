import { createElement, useSyncExternalStore } from 'react';
import { api, safe } from '../services/api';
import { iconComponent } from './categoryIcons';

// Categories come from the API (GET /categories): main categories, each with its subcategories. A listing or a
// need belongs to a subcategory. This store holds the tree for the whole site.
//
// It starts with the nine categories every version of the API accepts, so nothing is ever blank: if the request
// fails, or the API is older than the site during a release, people can still browse and post.

const leaf = (slug, label, extra = {}) => ({ slug, label, icon: 'trophy', applies_to: 'BOTH', keywords: [], listing_count: 0, ...extra });

const BUILT_IN = [
  {
    slug: 'sports',
    label: 'Sports',
    icon: 'trophy',
    listing_count: 0,
    children: [
      leaf('BADMINTON', 'Badminton'),
      leaf('TABLE_TENNIS', 'Table tennis'),
      leaf('POOL_SNOOKER', 'Pool / Snooker'),
      leaf('SQUASH', 'Squash'),
      leaf('TENNIS', 'Tennis'),
      leaf('CRICKET', 'Cricket'),
      leaf('FOOTBALL', 'Football'),
      leaf('BASKETBALL', 'Basketball'),
    ],
  },
  { slug: 'other', label: 'Other', icon: 'package', listing_count: 0, children: [leaf('OTHER', 'Other', { icon: 'package' })] },
];

// Old fixed codes still appear in old links and in the record of removed items.
const LEGACY = {
  BADMINTON: 'badminton-rackets',
  TABLE_TENNIS: 'table-tennis-bats',
  POOL_SNOOKER: 'pool-snooker-gear',
  SQUASH: 'tennis-squash-rackets',
  TENNIS: 'tennis-squash-rackets',
  CRICKET: 'cricket-bats',
  FOOTBALL: 'footballs',
  BASKETBALL: 'basketballs',
  OTHER: 'other-items',
};

let tree = BUILT_IN;
let loaded = false;
let index = new Map();
const listeners = new Set();

function rebuild() {
  index = new Map();
  for (const main of tree) {
    index.set(main.slug, { ...main, main: null });
    for (const child of main.children) index.set(child.slug, { ...child, main });
  }
}
rebuild();

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Fetch the tree once. A page change cancels reads that are still waiting, so a cancelled attempt is repeated. */
export async function loadCategories() {
  for (let attempt = 0; attempt < 4 && !loaded; attempt += 1) {
    const result = await safe(api.categories());
    if (result.ok && Array.isArray(result.data) && result.data.length) {
      tree = result.data;
      loaded = true;
      rebuild();
      listeners.forEach((listener) => listener());
      return;
    }
    if (!result.aborted) return; // a real failure: keep the built-in list
    await sleep(150);
  }
}

const subscribe = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

/** The category tree, re-rendering the caller when the real list arrives. */
export const useCategories = () => useSyncExternalStore(subscribe, () => tree);

export const findCategory = (slug) => index.get(slug) ?? index.get(LEGACY[slug]) ?? null;

const humanise = (value) => {
  const text = String(value ?? '').replace(/[_-]+/g, ' ').toLowerCase();
  return text.charAt(0).toUpperCase() + text.slice(1);
};

/** "Laptops". Never a raw code: an unknown slug is shown in plain words. */
export const categoryLabel = (slug) => (slug ? findCategory(slug)?.label ?? humanise(slug) : '');

/** "Electronics › Laptops". */
export function categoryPath(slug) {
  const found = findCategory(slug);
  if (!found) return categoryLabel(slug);
  return found.main ? `${found.main.label} › ${found.label}` : found.label;
}

/** The main category a slug belongs to (itself, when it is a main category). */
export const mainOf = (slug) => {
  const found = findCategory(slug);
  return found ? found.main ?? tree.find((main) => main.slug === found.slug) ?? null : null;
};

/** The category's line icon as an element, ready to drop into JSX: {iconOf(item.category)}. */
export const iconOf = (slug) => createElement(iconComponent(findCategory(slug)?.icon), { 'aria-hidden': true });

const appliesTo = (child, kind) => child.applies_to === 'BOTH' || child.applies_to === kind;

/** Subcategories a listing ("LISTING") or a need ("NEED") can be posted in, each with its main category. */
export function leavesFor(kind) {
  return tree.flatMap((main) => main.children.filter((child) => appliesTo(child, kind)).map((child) => ({ ...child, main })));
}

const words = (text) => String(text ?? '').toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);

/**
 * Up to `limit` subcategories that fit a title, best first. A word counts when it is one of the category's
 * keywords, a word of its name, or the start of one ("lapt" suggests Laptops). Phrases such as "power bank" count more.
 */
export function suggestCategories(title, kind, limit = 3) {
  const typed = words(title);
  const whole = ` ${typed.join(' ')} `;
  if (!typed.length) return [];

  const scored = [];
  for (const candidate of leavesFor(kind)) {
    if (/^other\b/i.test(candidate.label)) continue;
    const labelWords = words(candidate.label);
    let score = 0;
    for (const keyword of candidate.keywords ?? []) {
      if (keyword.includes(' ')) {
        if (whole.includes(` ${keyword} `)) score += 3;
      } else if (typed.includes(keyword)) score += 2;
    }
    for (const word of typed) {
      if (word.length < 3) continue;
      if (labelWords.some((labelWord) => labelWord === word || labelWord === `${word}s` || labelWord.startsWith(word))) score += 2;
    }
    if (score > 0) scored.push({ candidate, score });
  }
  return scored.sort((a, b) => b.score - a.score || b.candidate.listing_count - a.candidate.listing_count).slice(0, limit).map((entry) => entry.candidate);
}

/** Subcategories matching what was typed into the picker's search box. */
export function searchCategories(text, kind) {
  const needle = String(text ?? '').trim().toLowerCase();
  if (!needle) return [];
  return leavesFor(kind).filter(
    (candidate) =>
      candidate.label.toLowerCase().includes(needle) ||
      candidate.main.label.toLowerCase().includes(needle) ||
      (candidate.keywords ?? []).some((keyword) => keyword.includes(needle))
  );
}

export const popularCategories = (kind, limit = 6) =>
  leavesFor(kind).filter((candidate) => candidate.listing_count > 0).sort((a, b) => b.listing_count - a.listing_count).slice(0, limit);

// The last few categories picked on this device. Storage can be unavailable (private windows), so it never throws.
const RECENT_KEY = 'infy_recent_categories';

export function recentCategories(kind, limit = 4) {
  try {
    const slugs = JSON.parse(localStorage.getItem(RECENT_KEY) || '[]');
    const allowed = new Map(leavesFor(kind).map((candidate) => [candidate.slug, candidate]));
    return slugs.map((slug) => allowed.get(slug)).filter(Boolean).slice(0, limit);
  } catch {
    return [];
  }
}

export function rememberCategory(slug) {
  try {
    const slugs = JSON.parse(localStorage.getItem(RECENT_KEY) || '[]').filter((value) => value !== slug);
    localStorage.setItem(RECENT_KEY, JSON.stringify([slug, ...slugs].slice(0, 8)));
  } catch {
    // Remembering is a convenience only.
  }
}
