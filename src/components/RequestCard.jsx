import { useAuth } from '../context/AuthContext';
import { formatRupees } from '../utils/labels';
import { timeAgo } from '../utils/listingView';
import { Badge, Button, Icon } from './ui/index.js';
import { initialsOf } from './shell/AccountMenu';

const KIND = {
  BUY: { tone: 'sale', icon: 'tag', label: 'Want to buy' },
  RENT: { tone: 'rent', icon: 'repeat', label: 'Want to rent' },
  BORROW: { tone: 'lend', icon: 'hand', label: 'Want to borrow' },
};

/** One request. `compact` is the shorter card on Home (no description or name). */
export default function RequestCard({ need, onOffer, compact = false }) {
  const { user } = useAuth();
  const kind = KIND[need.need_type] ?? KIND.BUY;
  const mine = user?.id === need.user_id;
  return (
    <article className={`rq-card${compact ? ' is-compact' : ''}`} aria-label={need.title}>
      <div className="rq-top">
        <Badge tone={kind.tone} icon={kind.icon}>{kind.label}</Badge>
        <span>{timeAgo(need.created_at)}</span>
      </div>
      <h3>{need.title}</h3>
      {!compact && <p>{need.description}</p>}
      <div className="rq-facts">
        {need.budget > 0 && <span>Up to {formatRupees(need.budget)}</span>}
        {need.duration && <span>For {need.duration}</span>}
        <span><Icon name="pin" size={16} />{need.location}</span>
      </div>
      <div className="rq-foot">
        {!compact && (
          <span className="rq-who">
            {need.user_avatar_url
              ? <img className="rq-av" src={need.user_avatar_url} alt="" />
              : <span className="rq-av" aria-hidden="true">{initialsOf(need.user_name)}</span>}
            {need.user_name || 'A community member'}
          </span>
        )}
        {mine ? <span className="rq-own">Your request</span> : user ? (
          <Button variant="secondary" icon="hand" onClick={() => onOffer(need)}>I have this</Button>
        ) : (
          <Button variant="secondary" icon="hand" to="/login?next=%2Fneeds">Log in to offer</Button>
        )}
      </div>
    </article>
  );
}
