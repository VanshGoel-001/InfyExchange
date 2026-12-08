// How an API listing is shown on the new cards. Codes never reach the screen (see utils/labels.js).
import { categoryLabel } from './categories';
import { CONDITIONS, formatDate, labelOf, parseTime } from './labels';

export const TYPE_TONE = { SELL: 'sale', RENT: 'rent', LEND: 'lend', GIVEAWAY: 'free' };
const CARD_STATUS = { SOLD: 'sold', RENTED: 'rented', UNAVAILABLE: 'expired' };

/** "Just now", "2h ago", "Yesterday", "3d ago", "2w ago", then the date. */
export function timeAgo(iso) {
  const date = parseTime(iso);
  if (!date) return '';
  const minutes = Math.floor((Date.now() - date.getTime()) / 60_000);
  if (minutes < 1) return 'Just now';
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days === 1) return 'Yesterday';
  if (days < 7) return `${days}d ago`;
  if (days < 35) return `${Math.floor(days / 7)}w ago`;
  return formatDate(iso);
}

/** Props for <ListingCard>. */
export const cardProps = (item) => ({
  type: TYPE_TONE[item.listing_type] ?? 'sale',
  status: CARD_STATUS[item.status],
  title: item.title,
  price: item.price,
  unit: item.price_unit ?? undefined,
  image: item.image_url ?? undefined,
  imageAlt: item.title,
  imageLabel: categoryLabel(item.category),
  note: labelOf(CONDITIONS, item.condition),
  location: item.location,
  posted: timeAgo(item.created_at),
  to: `/listings/${item.id}`,
});
