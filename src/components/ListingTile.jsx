import { toggleSaved, useSaved } from '../utils/saved';
import { cardProps } from '../utils/listingView';
import { ListingCard } from './ui/index.js';

/** An API listing as a card, with its save heart. */
export default function ListingTile({ item }) {
  const saved = useSaved(item.id);
  return <ListingCard {...cardProps(item)} saved={saved} onSave={() => toggleSaved(item.id)} />;
}
