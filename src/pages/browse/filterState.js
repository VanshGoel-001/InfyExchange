// The address bar is the source of truth for Browse, with the same parameter names as before, so shared
// links and the Back button keep working.
import { categoryLabel } from '../../utils/categories';
import { CONDITIONS, LISTING_TYPES, formatRupees, labelOf } from '../../utils/labels';

export const PRICE_MAX = 4000;
export const FILTER_KEYS = ['search', 'category', 'listing_type', 'condition', 'pickup_area_id', 'block_no', 'min_price', 'max_price'];

/** A copy of `params` with `changes` applied; an empty value removes the key. */
export function withChanges(params, changes) {
  const next = new URLSearchParams(params);
  for (const [key, value] of Object.entries(changes)) {
    if (value === '' || value == null) next.delete(key);
    else next.set(key, value);
  }
  return next;
}

/** Only the filters, as a plain object for the API. */
export const filtersOf = (params) =>
  Object.fromEntries(FILTER_KEYS.filter((key) => params.get(key)).map((key) => [key, params.get(key)]));

export const priceText = (value) => (value >= PRICE_MAX ? `${formatRupees(PRICE_MAX)}+` : formatRupees(value));

/** Counts are an extra: an answer that is not the expected shape is treated as no counts, never as a crash. */
export const usableFacets = (load) => (load.status === 'ready' && load.data?.listing_types ? load.data : null);

/** The removable chips above the grid: [{ label, changes }]. */
export function activeFilters(params, areas) {
  const get = (key) => params.get(key);
  const list = [];
  if (get('listing_type')) list.push({ label: labelOf(LISTING_TYPES, get('listing_type')), changes: { listing_type: '' } });
  if (get('category')) list.push({ label: categoryLabel(get('category')), changes: { category: '' } });
  if (get('condition')) list.push({ label: labelOf(CONDITIONS, get('condition')), changes: { condition: '' } });
  if (get('pickup_area_id')) {
    const area = areas?.find((a) => String(a.id) === get('pickup_area_id'));
    list.push({ label: area?.name ?? 'Pickup area', changes: { pickup_area_id: '', block_no: '' } });
  }
  if (get('block_no')) list.push({ label: `Block ${get('block_no')}`, changes: { block_no: '' } });
  if (get('min_price') || get('max_price')) {
    const low = formatRupees(Number(get('min_price') || 0));
    const high = get('max_price') ? formatRupees(Number(get('max_price'))) : 'any price';
    list.push({ label: `${low} to ${high}`, changes: { min_price: '', max_price: '' } });
  }
  if (get('search')) list.push({ label: `“${get('search')}”`, changes: { search: '' } });
  return list;
}
