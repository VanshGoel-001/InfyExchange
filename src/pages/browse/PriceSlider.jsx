import { useEffect, useRef, useState } from 'react';
import { PRICE_MAX, priceText } from './filterState';

const GAP = 100;
const STEP = 50;

/**
 * Two native range inputs on one track, so the keyboard and screen readers work as usual. The labels move live;
 * the filter applies 300 ms after the last movement. At the top end there is no upper limit.
 */
export default function PriceSlider({ min, max, histogram, onApply, delay = 300 }) {
  const [low, setLow] = useState(min);
  const [high, setHigh] = useState(max);
  const timer = useRef(null);

  useEffect(() => {
    setLow(min);
    setHigh(max);
  }, [min, max]);
  useEffect(() => () => clearTimeout(timer.current), []);

  const later = (nextLow, nextHigh) => {
    clearTimeout(timer.current);
    if (!delay) onApply(nextLow, nextHigh);
    else timer.current = setTimeout(() => onApply(nextLow, nextHigh), delay);
  };
  const moveLow = (value) => {
    const next = Math.min(Number(value), high - GAP);
    setLow(next);
    later(next, high);
  };
  const moveHigh = (value) => {
    const next = Math.max(Number(value), low + GAP);
    setHigh(next);
    later(low, next);
  };

  const tallest = Math.max(1, ...(histogram ?? []));
  const percent = (value) => (value / PRICE_MAX) * 100;

  return (
    <div className="br-price">
      {histogram && (
        <div className="br-hist" aria-hidden="true">
          {histogram.map((count, i) => {
            const from = i * (PRICE_MAX / histogram.length);
            const to = from + PRICE_MAX / histogram.length;
            return <span key={i} data-in={to > low && from < high} style={{ height: `${4 + (count / tallest) * 36}px` }} />;
          })}
        </div>
      )}
      <div className="br-range">
        <div className="br-track" />
        <div className="br-fill" style={{ left: `${percent(low)}%`, width: `${percent(high - low)}%` }} />
        <input type="range" min="0" max={PRICE_MAX} step={STEP} value={low} onChange={(e) => moveLow(e.target.value)} aria-label="Minimum price" aria-valuetext={priceText(low)} />
        <input type="range" min="0" max={PRICE_MAX} step={STEP} value={high} onChange={(e) => moveHigh(e.target.value)} aria-label="Maximum price" aria-valuetext={priceText(high)} />
      </div>
      <div className="br-price-out">
        <output>{priceText(low)}</output>
        <output>{priceText(high)}</output>
      </div>
      <p className="br-note">Applies to items for sale and rent.</p>
    </div>
  );
}
