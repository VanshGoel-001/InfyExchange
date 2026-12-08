// Night Cravings is its own section. It shows food only: these are fixed filters the person cannot change.
// Snack subcategories of "Food & supplements", never the supplements.
export const SNACK_SLUGS = ['packaged-snacks', 'biscuits', 'chocolates', 'instant-noodles', 'breakfast-cereals', 'energy-bars', 'other-packaged-food', 'drinks'];

const SWEET = ['chocolates', 'biscuits', 'energy-bars'];
const INSTANT = ['instant-noodles', 'breakfast-cereals'];

export const CRAVINGS = [
  { id: 'any', label: 'Anything', slugs: SNACK_SLUGS },
  { id: 'sweet', label: 'Sweet', slugs: SWEET },
  { id: 'salty', label: 'Salty', slugs: ['packaged-snacks'] },
  { id: 'instant', label: 'Instant', slugs: INSTANT },
  { id: 'drinks', label: 'Drinks', slugs: ['drinks'] },
];

// The shelves, in the order of the design. "Just added" comes first and is built from everything.
export const SHELVES = [
  { id: 'drinks', title: 'Drinks', note: 'Cold ones', slugs: ['drinks'] },
  { id: 'sweet', title: 'Sweet', note: 'Ladoos, barfi, chocolate', slugs: SWEET },
  { id: 'salty', title: 'Salty and instant', note: 'Namkeen, chips, noodles', slugs: ['packaged-snacks', ...INSTANT] },
];

export const CHEAP = 50;

/** Snacks only, for sale or given away: nothing else belongs in the fridge. */
export const isSnack = (item) => SNACK_SLUGS.includes(item.category) && ['SELL', 'GIVEAWAY'].includes(item.listing_type);

/** Which colour a sticker without a photo gets. */
export const stickerKind = (slug) => (SWEET.includes(slug) ? 'sweet' : slug === 'drinks' ? 'drink' : 'salty');

/** Nearest block first once the viewer has said where they are; otherwise newest first (the API's order). */
export function byNearest(items, block) {
  if (!block) return items;
  const distance = (item) => (item.block_no ? Math.abs(item.block_no - block) : Number.MAX_SAFE_INTEGER);
  return [...items].sort((a, b) => distance(a) - distance(b));
}
