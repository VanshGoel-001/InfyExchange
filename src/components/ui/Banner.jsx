import Icon, { cx } from './Icon';

const ICON = { info: 'info', success: 'check', warning: 'alert', danger: 'alert' };

export default function Banner({ tone = 'info', title, children, action, className }) {
  return (
    <div className={cx('cm-banner', `cm-banner-${tone}`, className)} role={tone === 'danger' || tone === 'warning' ? 'alert' : 'note'}>
      <Icon name={ICON[tone]} size={24} />
      <div>
        {title ? <p className="cm-banner-title">{title}</p> : null}
        {children ? <p className="cm-banner-body">{children}</p> : null}
        {action ? <div className="cm-banner-act">{action}</div> : null}
      </div>
    </div>
  );
}
