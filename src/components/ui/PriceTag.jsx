import { cx } from './Icon';

const money = (n) => {
  const x = Number(n);
  return Number.isNaN(x) ? String(n) : x.toLocaleString('en-IN');
};

// Lend shows "Free to borrow", give away shows "Free"; rent adds its unit.
export default function PriceTag({ type = 'sale', amount, unit, currency = '₹', size = 'md', className }) {
  return (
    <div className={cx('cm-pt', `cm-pt-${size}`, `cm-pt-${type}`, className)}>
      {type === 'free' && <span className="cm-pt-amount">Free</span>}
      {type === 'lend' && (
        <>
          <span className="cm-pt-amount">Free to borrow</span>
          {unit ? <span className="cm-pt-unit">up to 1 {unit}</span> : null}
        </>
      )}
      {(type === 'sale' || type === 'rent') && (
        <>
          <span className="cm-pt-amount cm-price">{currency}{money(amount)}</span>
          {type === 'rent' ? <span className="cm-pt-unit">/ {unit || 'day'}</span> : null}
        </>
      )}
    </div>
  );
}
