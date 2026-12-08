import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import Badge from './Badge';
import Icon, { cx } from './Icon';
import PriceTag from './PriceTag';

const STATUS = { reserved: 'Reserved', sold: 'Sold', rented: 'Rented out', lent: 'Lent out', given: 'Given away', expired: 'No longer available' };

// Photo first, then price, title, place and age. `to` makes the whole card one link.
// The save heart only shows when `onSave` is given (the API has no saved items yet).
export default function ListingCard({ type = 'sale', status, image, imageAlt = '', imageLabel = 'Photo', to, title, price, unit, currency, note, location, posted, saved, onSave, className }) {
  const dimmed = status && status !== 'available' ? status : null;
  // A photo that fails to load becomes the placeholder, never a broken-image icon.
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [image]);
  return (
    <article className={cx('cm-card', className)} aria-label={title}>
      <div className="cm-card-media">
        {image && !failed ? <img src={image} alt={imageAlt} loading="lazy" decoding="async" onError={() => setFailed(true)} /> : (
          <>
            <Icon name="image" size={24} />
            <span>{imageLabel}</span>
          </>
        )}
        <span className="cm-card-type"><Badge tone={type} /></span>
        {dimmed && <div className="cm-card-dim"><Badge tone="neutral">{STATUS[dimmed] || dimmed}</Badge></div>}
        {onSave && (
          <button type="button" className="cm-card-save" aria-pressed={saved ? 'true' : 'false'} aria-label={saved ? 'Remove from saved' : 'Save listing'} onClick={onSave}>
            <Icon name="heart" size={20} filled={!!saved} />
          </button>
        )}
      </div>
      <div className="cm-card-body">
        <PriceTag type={type} amount={price} unit={unit} currency={currency} size="md" />
        <h3 className="cm-card-title">{to ? <Link className="cm-card-link" to={to}>{title}</Link> : title}</h3>
        {note ? <div className="cm-card-note">{note}</div> : null}
        <div className="cm-card-meta">
          <Icon name="pin" size={16} />
          <span>{[location, posted ? ` · ${posted}` : ''].join('')}</span>
        </div>
      </div>
    </article>
  );
}
