import Icon, { cx } from './Icon';

const initials = (name) => {
  const parts = String(name || '?').trim().split(/\s+/);
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase();
};

export default function MemberChip({ name, photo, role, joined, verified, size, className }) {
  return (
    <div className={cx('cm-mem', size === 'sm' && 'cm-mem-sm', className)}>
      {photo ? <img className="cm-av" src={photo} alt="" /> : <div className="cm-av" aria-hidden="true">{initials(name)}</div>}
      <div>
        <div className="cm-mem-name">
          <span>{name}</span>
          {verified ? <span className="cm-mem-ver"><Icon name="shield" size={16} />Verified email</span> : null}
        </div>
        {(role || joined) ? <div className="cm-mem-line">{[role, joined ? `joined ${joined}` : null].filter(Boolean).join(' · ')}</div> : null}
      </div>
    </div>
  );
}
