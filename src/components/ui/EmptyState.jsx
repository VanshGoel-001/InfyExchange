import Icon, { cx } from './Icon';

export default function EmptyState({ icon = 'search', title, children, action, className }) {
  return (
    <div className={cx('cm-empty', className)}>
      <div className="cm-empty-ic"><Icon name={icon} size={24} /></div>
      <h3>{title}</h3>
      {children ? <p>{children}</p> : null}
      {action ? <div>{action}</div> : null}
    </div>
  );
}
