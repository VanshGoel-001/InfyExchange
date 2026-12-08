import { useId } from 'react';
import Icon, { cx } from './Icon';

// Label above, hint below, error with an icon. The error is announced through aria-describedby.
export default function TextField({ label, hint, error, icon, className, ...rest }) {
  const id = useId();
  const describedBy = [hint ? `${id}-hint` : null, error ? `${id}-err` : null].filter(Boolean).join(' ') || undefined;
  return (
    <div className={cx('cm-field', className)}>
      <label className="cm-field-label" htmlFor={id}>{label}</label>
      <div className="cm-field-wrap">
        {icon ? <Icon name={icon} size={20} /> : null}
        <input {...rest} id={id} className={cx('cm-input', icon && 'cm-input-icon')} aria-invalid={error ? 'true' : undefined} aria-describedby={describedBy} />
      </div>
      {hint ? <div id={`${id}-hint`} className="cm-field-hint">{hint}</div> : null}
      {error ? <div id={`${id}-err`} className="cm-field-err"><Icon name="alert" size={16} />{error}</div> : null}
    </div>
  );
}
