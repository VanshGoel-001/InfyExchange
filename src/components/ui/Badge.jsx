import Icon, { cx } from './Icon';

// The four listing types always carry an icon and a word; other tones are plain labels.
export const TYPE = {
  sale: { icon: 'tag', label: 'For sale' },
  rent: { icon: 'repeat', label: 'For rent' },
  lend: { icon: 'hand', label: 'To lend' },
  free: { icon: 'gift', label: 'Give away' },
};

export default function Badge({ tone = 'neutral', icon, className, children }) {
  const type = TYPE[tone];
  const glyph = icon || type?.icon;
  return (
    <span className={cx('cm-badge', `cm-badge-${tone}`, className)}>
      {glyph ? <Icon name={glyph} size={16} /> : null}
      {children || type?.label}
    </span>
  );
}
