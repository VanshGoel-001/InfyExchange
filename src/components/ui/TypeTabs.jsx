import { useRef } from 'react';
import Icon, { cx } from './Icon';

// A segmented control with roving focus: arrows, Home and End move between tabs.
export default function TypeTabs({ options = [], value, onChange, label = 'Listing type', className }) {
  const ref = useRef(null);
  const move = (event, i) => {
    const k = event.key;
    let next = null;
    if (k === 'ArrowRight') next = (i + 1) % options.length;
    else if (k === 'ArrowLeft') next = (i - 1 + options.length) % options.length;
    else if (k === 'Home') next = 0;
    else if (k === 'End') next = options.length - 1;
    if (next == null) return;
    event.preventDefault();
    onChange?.(options[next].id);
    ref.current?.querySelectorAll('[role="tab"]')[next]?.focus();
  };
  return (
    <div ref={ref} role="tablist" aria-label={label} className={cx('cm-tabs', className)}>
      {options.map((o, i) => {
        const selected = o.id === value;
        return (
          <button key={o.id} role="tab" type="button" aria-selected={selected ? 'true' : 'false'} tabIndex={selected ? 0 : -1} className="cm-tab" onClick={() => onChange?.(o.id)} onKeyDown={(e) => move(e, i)}>
            {o.icon ? <Icon name={o.icon} size={16} /> : null}
            {o.label}
          </button>
        );
      })}
    </div>
  );
}
