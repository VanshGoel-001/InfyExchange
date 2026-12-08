import { useEffect, useState } from 'react';
import { InlineError } from '../../components/Section';
import { Badge } from '../../components/ui/index.js';
import { useLoad } from '../../hooks/useLoad';
import { api } from '../../services/api';
import { courtStatus } from '../../utils/foodCourts';

function Court({ title, line, note, badge }) {
  return (
    <li>
      <div>
        <b>{title}</b>
        <span>{line}</span>
        {note && <small>{note}</small>}
      </div>
      {badge}
    </li>
  );
}

/** "Nothing you fancy?": the courts open now, then the rest in one card. Hidden until an admin lists any. */
export default function FoodCourts() {
  const load = useLoad(() => api.foodCourts(), []);
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 30_000);
    return () => clearInterval(timer);
  }, []);

  const courts = Array.isArray(load.data) ? load.data.map((court) => ({ ...court, status: courtStatus(court, now) })) : [];
  if (load.status === 'failed' && !courts.length) {
    return <section className="nc-courts"><InlineError error={load.error} context="generic" onRetry={load.reload} /></section>;
  }
  if (!courts.length) return null;

  const open = courts.filter((court) => court.status.open).sort((a, b) => b.status.minutesLeft - a.status.minutesLeft);
  const closed = courts.filter((court) => !court.status.open).sort((a, b) => a.status.opensAt - b.status.opensAt);
  const walk = (court) => (court.walk_minutes ? ` · ${court.walk_minutes} min walk` : '');

  return (
    <section className="nc-courts" aria-label="Food courts">
      <div className="nc-courts-head">
        <h3>{open.length ? 'Nothing you fancy? Food courts still open' : 'Nothing you fancy? All food courts are closed now'}</h3>
        <span>From posted timings</span>
      </div>
      <ul>
        {open.map((court) => (
          <Court
            key={court.id}
            title={court.name}
            line={`${court.status.text}${walk(court)}`}
            note={court.note}
            badge={court.status.soon
              ? <Badge tone="danger" icon="clock">{court.status.minutesLeft} min left</Badge>
              : <Badge tone="success" icon="check">Open</Badge>}
          />
        ))}
        {closed.length === 1 && <Court title={closed[0].name} line={closed[0].status.text} badge={<Badge icon="lock">Closed</Badge>} />}
        {closed.length > 1 && (
          <Court
            title={`${closed.length} ${open.length ? 'others' : 'food courts'}`}
            // The first of them to open again.
            line={`${closed[0].status.text} · ${closed[0].name} first`}
            badge={<Badge icon="lock">Closed</Badge>}
          />
        )}
      </ul>
    </section>
  );
}
