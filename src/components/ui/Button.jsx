import { Link } from 'react-router-dom';
import Icon, { cx } from './Icon';

// One primary action per view. Pass `to` to render a router link that looks like a button.
export default function Button({ variant = 'primary', size, fullWidth, loading, icon, className, children, disabled, type = 'button', to, ...rest }) {
  const classes = cx('cm-btn', `cm-btn-${variant}`, size === 'lg' && 'cm-btn-lg', fullWidth && 'cm-btn-full', className);
  const inner = (
    <>
      {loading ? <span className="cm-spin" aria-hidden="true" /> : icon ? <Icon name={icon} /> : null}
      <span>{children}</span>
    </>
  );
  if (to && !disabled) return <Link to={to} className={classes} {...rest}>{inner}</Link>;
  return (
    <button type={type} disabled={disabled || loading} aria-busy={loading ? 'true' : undefined} className={classes} {...rest}>
      {inner}
    </button>
  );
}
