import Icon, { cx } from './Icon';

// A toggle. A selected chip shows a check, so state never depends on colour alone.
export default function FilterChip({ selected, children, className, ...rest }) {
  return (
    <button type="button" aria-pressed={selected ? 'true' : 'false'} className={cx('cm-chip', className)} {...rest}>
      {selected ? <Icon name="check" size={16} /> : null}
      {children}
    </button>
  );
}
