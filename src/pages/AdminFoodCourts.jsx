import { useState } from 'react';
import { InlineError } from '../components/Section';
import { Field } from '../components/Ui';
import { useAuth } from '../context/AuthContext';
import { useLoad } from '../hooks/useLoad';
import { api, toFailure } from '../services/api';
import { DAYS, courtStatus } from '../utils/foodCourts';
import { failureCopy } from '../utils/messages';

const short = (day) => day.slice(0, 3).replace(/^./, (c) => c.toUpperCase());
const EMPTY = { name: '', location: '', walk_minutes: '', note: '', hours: Object.fromEntries(DAYS.map((d) => [d, ''])) };

// One court's form. What was typed stays if the server refuses it.
function CourtForm({ court, busy, error, onSave, onCancel }) {
  const [values, setValues] = useState(() => ({
    ...EMPTY,
    ...(court && { name: court.name, location: court.location ?? '', walk_minutes: court.walk_minutes ?? '', note: court.note ?? '', hours: { ...EMPTY.hours, ...court.hours } }),
  }));
  const set = (key, value) => setValues((v) => ({ ...v, [key]: value }));
  const setDay = (day, value) => setValues((v) => ({ ...v, hours: { ...v.hours, [day]: value } }));

  return (
    <form
      className="ad-court-form"
      onSubmit={(e) => {
        e.preventDefault();
        onSave({
          name: values.name,
          location: values.location.trim() || null,
          walk_minutes: values.walk_minutes === '' ? null : Number(values.walk_minutes),
          note: values.note.trim() || null,
          hours: values.hours,
        });
      }}
    >
      <h3>{court ? `Edit ${court.name}` : 'Add a food court'}</h3>
      <Field label="Name"><input value={values.name} maxLength={60} onChange={(e) => set('name', e.target.value)} required /></Field>
      <Field label="Where it is, optional"><input value={values.location} maxLength={120} onChange={(e) => set('location', e.target.value)} /></Field>
      <Field label="Walking minutes, optional"><input value={values.walk_minutes} inputMode="numeric" onChange={(e) => set('walk_minutes', e.target.value.replace(/\D/g, '').slice(0, 3))} /></Field>
      <Field label="Note, optional"><input value={values.note} maxLength={300} onChange={(e) => set('note', e.target.value)} /></Field>
      <fieldset>
        <legend>Opening times, like 07:00-10:30, 19:00-22:00. Leave a day empty when closed; 00:00-24:00 is all day.</legend>
        {DAYS.map((day) => (
          <label key={day}>
            <span>{short(day)}</span>
            <input value={values.hours[day]} onChange={(e) => setDay(day, e.target.value)} placeholder="Closed" />
          </label>
        ))}
        <button type="button" className="link-button" onClick={() => setValues((v) => ({ ...v, hours: Object.fromEntries(DAYS.map((d) => [d, v.hours.monday])) }))}>
          Copy Monday to every day
        </button>
      </fieldset>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="button-row">
        <button type="submit" className="primary" disabled={busy || !values.name.trim()}>{busy ? 'Saving…' : 'Save'}</button>
        <button type="button" className="outline" onClick={onCancel} disabled={busy}>Cancel</button>
      </div>
    </form>
  );
}

export default function AdminFoodCourts() {
  const { token } = useAuth();
  const load = useLoad(() => api.adminFoodCourts(token), [token]);
  const [editing, setEditing] = useState(null); // 'new', a court, or null
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const run = async (call, done) => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await call();
      await load.reload();
      setEditing(null);
      setNotice(done);
    } catch (e) {
      const failure = toFailure(e);
      setError(['invalid', 'conflict'].includes(failure.kind) ? failure.message : failureCopy(failure, 'save').text);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel table">
      <div className="admin-head">
        <h2>Food courts <small>({load.data?.length ?? '…'})</small></h2>
        {!editing && <button type="button" className="primary compact" onClick={() => { setError(''); setEditing('new'); }}>Add a food court</button>}
      </div>
      <p className="form-lead">Night Cravings shows these and works out which are open from the times here (India time). A hidden court is not shown to members.</p>
      {notice && <p role="status" className="flash">{notice}</p>}
      {!editing && error && <p role="alert" className="error">{error}</p>}
      {load.status === 'failed' && !load.data && <InlineError error={load.error} context="generic" onRetry={load.reload} />}

      {editing && (
        <CourtForm
          court={editing === 'new' ? null : editing}
          busy={busy}
          error={error}
          onCancel={() => setEditing(null)}
          onSave={(body) => run(
            () => (editing === 'new' ? api.adminCreateFoodCourt(body, token) : api.adminUpdateFoodCourt(editing.id, body, token)),
            `“${body.name.trim()}” was saved.`
          )}
        />
      )}

      {load.data && (
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Food courts table">
          <div className="table-head" style={{ '--cols': '1.4fr 2.4fr 1.2fr 1.2fr' }}>
            <span>Name</span><span>Monday · Saturday · Sunday</span><span>Right now</span><span />
          </div>
          {load.data.map((court) => (
            <div className="table-row" key={court.id} style={{ '--cols': '1.4fr 2.4fr 1.2fr 1.2fr' }}>
              <b>{court.name} <small>{court.location}</small></b>
              <small className="wrap">{['monday', 'saturday', 'sunday'].map((d) => court.hours[d] || 'closed').join(' · ')}</small>
              <span>{court.is_active ? courtStatus(court).text : 'Hidden'}</span>
              <span className="button-row">
                <button type="button" className="outline compact" disabled={busy} onClick={() => { setError(''); setEditing(court); }}>Edit</button>
                <button
                  type="button"
                  className="outline compact"
                  disabled={busy}
                  onClick={() => run(() => api.adminUpdateFoodCourt(court.id, { is_active: !court.is_active }, token), `${court.name} is now ${court.is_active ? 'hidden' : 'shown'}.`)}
                >
                  {court.is_active ? 'Hide' : 'Show'}
                </button>
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
