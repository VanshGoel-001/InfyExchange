import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Pill } from '../components/Ui';
import { InlineError } from '../components/Section';
import { useAuth } from '../context/AuthContext';
import { useLoad } from '../hooks/useLoad';
import { useDialogs } from '../hooks/useDialogs';
import { api, toFailure } from '../services/api';
import { failureCopy } from '../utils/messages';
import { formatDateTime } from '../utils/labels';

const TONES = { OPEN: 'pending', RESOLVED: 'status', DISMISSED: 'blue' };
const LABELS = { OPEN: 'Open', RESOLVED: 'Resolved', DISMISSED: 'Dismissed' };

/** Reports that a listing breaks the rules. Resolve it (after removing or fixing it) or dismiss it. */
export default function AdminListingReports() {
  const { token } = useAuth();
  const load = useLoad(() => api.adminListingReports(null, token), [token]);
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState('');
  const dialogs = useDialogs();

  const decide = async (report, action) => {
    const note = await dialogs.prompt(action === 'resolve' ? 'What was done about it? (optional)' : 'Why is nothing wrong? (optional)', '', { max: 200, confirmLabel: action === 'resolve' ? 'Resolve' : 'Dismiss' });
    if (note === null) return;
    setBusy(report.id);
    setError('');
    try {
      await api.adminDecideListingReport(report.id, { action, note: note.trim() || undefined }, token);
      await load.reload();
    } catch (err) {
      setError(failureCopy(toFailure(err), 'generic').text);
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="panel table">
      {dialogs.element}
      <h2>Reported listings <small>({load.data?.total ?? '…'})</small></h2>
      <p className="form-lead">Members report listings that break the rules, for example kitchen goods or anything else not allowed on campus. Delete the listing from the Listings tab if it must go, then resolve the report.</p>
      {error && <p role="alert" className="error">{error}</p>}
      {load.status === 'failed' && !load.data && <InlineError error={load.error} context="generic" onRetry={load.reload} />}
      {load.data && (
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Reported listings table">
          <div className="table-head" style={{ '--cols': '1fr 1.6fr 1fr 2fr 1.2fr' }}>
            <span>When</span><span>Listing</span><span>Reported by</span><span>What they said</span><span>Status</span>
          </div>
          {load.data.items.map((report) => (
            <div className="table-row" key={report.id} style={{ '--cols': '1fr 1.6fr 1fr 2fr 1.2fr' }}>
              <small>{formatDateTime(report.created_at)}</small>
              <b>
                {report.listing_id ? <Link to={`/listings/${report.listing_id}`}>{report.listing_title}</Link> : report.listing_title}
                {!report.listing_id && <small>Listing removed</small>}
              </b>
              <span>{report.reporter_name}</span>
              <small className="wrap">{report.reason}</small>
              <span>
                <Pill tone={TONES[report.status]}>{LABELS[report.status]}</Pill>
                {report.note && <small className="wrap">{report.note}</small>}
                {report.status === 'OPEN' && (
                  <span className="button-row">
                    <button className="primary compact" disabled={busy === report.id} onClick={() => decide(report, 'resolve')}>Resolve</button>
                    <button className="outline compact" disabled={busy === report.id} onClick={() => decide(report, 'dismiss')}>Dismiss</button>
                  </span>
                )}
              </span>
            </div>
          ))}
        </div>
      )}
      {load.data && !load.data.items.length && <p className="empty">No listings have been reported.</p>}
    </section>
  );
}
