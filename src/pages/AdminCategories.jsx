import { useMemo, useState } from 'react';
import { ArrowDown, ArrowUp } from 'lucide-react';
import { CategorySheet } from '../components/CategoryPicker';
import { InlineError } from '../components/Section';
import { useAuth } from '../context/AuthContext';
import { useLoad } from '../hooks/useLoad';
import { useDialogs } from '../hooks/useDialogs';
import { api, toFailure } from '../services/api';
import { failureCopy } from '../utils/messages';
import { ICON_KEYS, iconComponent } from '../utils/categoryIcons';
import { loadCategories } from '../utils/categories';

const APPLIES = [
  ['BOTH', 'Listings and needs'],
  ['LISTING', 'Listings only'],
  ['NEED', 'Needs only'],
];

function IconGrid({ value, onChange }) {
  return (
    <div className="icon-grid" role="radiogroup" aria-label="Icon">
      {ICON_KEYS.map((key) => {
        const Icon = iconComponent(key);
        return (
          <button key={key} type="button" role="radio" aria-checked={value === key} aria-label={key} className={`icon-pick${value === key ? ' selected' : ''}`} onClick={() => onChange(key)}>
            <Icon aria-hidden="true" />
          </button>
        );
      })}
    </div>
  );
}

/** Add or edit one category: name, icon, search words, who can use it. A hidden category keeps its old listings. */
function Editor({ row, mains, parentId, onSave, onCancel, busy }) {
  const [label, setLabel] = useState(row?.label ?? '');
  const [icon, setIcon] = useState(row?.icon ?? '');
  const [keywords, setKeywords] = useState(row?.keywords ?? '');
  const [appliesTo, setAppliesTo] = useState(row?.applies_to ?? 'BOTH');
  const isMain = row ? row.parent_id == null : parentId == null;

  return (
    <form
      className="category-editor"
      onSubmit={(event) => {
        event.preventDefault();
        onSave({ label: label.trim(), icon: icon || undefined, keywords: keywords.trim(), applies_to: appliesTo });
      }}
    >
      <label>Name<input value={label} maxLength={60} onChange={(event) => setLabel(event.target.value)} placeholder={isMain ? 'e.g. Games' : 'e.g. Chess sets'} /></label>
      <label>Words that find it<input value={keywords} maxLength={500} onChange={(event) => setKeywords(event.target.value)} placeholder="chess, board game, carrom (separate with commas)" /></label>
      {!isMain && (
        <div className="options">
          <span className="field-label">Who can use it</span>
          <div className="option-row">
            {APPLIES.map(([value, text]) => (
              <label key={value} className={`option${appliesTo === value ? ' selected' : ''}`}>
                <input type="radio" name="applies" checked={appliesTo === value} onChange={() => setAppliesTo(value)} />
                {text}
              </label>
            ))}
          </div>
        </div>
      )}
      <div>
        <span className="field-label">Icon</span>
        <IconGrid value={icon} onChange={setIcon} />
      </div>
      <div className="button-row">
        <button className="primary compact" disabled={busy || label.trim().length < 2}>{busy ? 'Saving…' : 'Save'}</button>
        <button type="button" className="outline compact" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

/** The Categories tab: every main category with its subcategories, searchable, with counts. */
export default function AdminCategories() {
  const dialogs = useDialogs();
  const { token } = useAuth();
  const load = useLoad(() => api.adminCategories(token), [token]);
  const [term, setTerm] = useState('');
  const [editing, setEditing] = useState(null); // { row } or { parentId } for a new one
  const [merging, setMerging] = useState(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [problem, setProblem] = useState(null);

  const rows = load.data;
  const groups = useMemo(() => {
    if (!rows) return [];
    const mains = rows.filter((row) => row.parent_id == null);
    const needle = term.trim().toLowerCase();
    return mains
      .map((main) => ({
        main,
        children: rows.filter((row) => row.parent_id === main.id && (!needle || `${row.label} ${row.keywords}`.toLowerCase().includes(needle))),
      }))
      .filter((group) => !needle || group.children.length || group.main.label.toLowerCase().includes(needle));
  }, [rows, term]);

  const run = async (call, done) => {
    setBusy(true);
    setProblem(null);
    setNotice('');
    try {
      await call();
      setNotice(done);
      setEditing(null);
      await load.reload();
      loadCategories();
    } catch (err) {
      setProblem(toFailure(err));
    } finally {
      setBusy(false);
    }
  };

  const save = (data) =>
    editing.row
      ? run(() => api.adminUpdateCategory(editing.row.id, { label: data.label, icon: data.icon, keywords: data.keywords, ...(editing.row.parent_id != null ? { applies_to: data.applies_to } : {}) }, token), `“${data.label}” was saved.`)
      : run(() => api.adminCreateCategory({ ...data, parent_id: editing.parentId ?? null, icon: data.icon }, token), `“${data.label}” was added.`);

  const toggle = (row) =>
    run(() => api.adminUpdateCategory(row.id, { is_active: !row.is_active }, token), `“${row.label}” is now ${row.is_active ? 'hidden' : 'shown'}.`);

  const move = (row, direction) => run(() => api.adminUpdateCategory(row.id, { move: direction }, token), 'Order changed.');

  const Row = ({ row, first, last, main }) => {
    const Icon = iconComponent(row.icon);
    return (
      <div className={`category-row${main ? ' main' : ''}${row.is_active ? '' : ' hidden-row'}`}>
        <span className="category-name">
          <Icon aria-hidden="true" />
          <b>{row.label}</b>
          {!row.is_active && <small className="pill pending">Hidden</small>}
          {row.applies_to !== 'BOTH' && <small className="pill blue">{row.applies_to === 'NEED' ? 'Needs only' : 'Listings only'}</small>}
        </span>
        <small className="category-count">{row.listings} listings · {row.needs} needs</small>
        <span className="button-row">
          <button className="outline compact" disabled={busy || first} aria-label={`Move ${row.label} up`} onClick={() => move(row, 'up')}><ArrowUp aria-hidden="true" /></button>
          <button className="outline compact" disabled={busy || last} aria-label={`Move ${row.label} down`} onClick={() => move(row, 'down')}><ArrowDown aria-hidden="true" /></button>
          <button className="outline compact" disabled={busy} onClick={() => setEditing({ row })}>Edit</button>
          {!main && (row.listings > 0 || row.needs > 0) && <button className="outline compact" disabled={busy} onClick={() => setMerging(row)}>Merge into…</button>}
          <button className={row.is_active ? 'danger compact' : 'primary compact'} disabled={busy} onClick={() => toggle(row)}>{row.is_active ? 'Hide' : 'Show'}</button>
        </span>
      </div>
    );
  };

  return (
    <section className="panel table">
      <div className="admin-head">
        <h2>Categories <small>({rows ? rows.filter((row) => row.parent_id != null).length : '…'} subcategories)</small></h2>
        <form className="admin-search" onSubmit={(event) => event.preventDefault()}>
          <input aria-label="Search categories" value={term} onChange={(event) => setTerm(event.target.value)} placeholder="Search categories" />
        </form>
      </div>
      <p className="form-lead">
        Members choose a subcategory when they post. A category that has listings is hidden or merged, never deleted, so nothing already posted is lost. Add a new main category only when there are enough listings to justify it.
      </p>
      {notice && <p role="status" className="flash">{notice}</p>}
      {problem && <p role="alert" className="error">{failureCopy(problem, 'save').text}</p>}
      {load.status === 'failed' && !rows && <InlineError error={load.error} context="generic" onRetry={load.reload} />}

      <button type="button" className="primary compact" onClick={() => setEditing({ parentId: null })}>Add a main category</button>
      {editing && editing.row == null && editing.parentId == null && <Editor mains={groups} parentId={null} busy={busy} onSave={save} onCancel={() => setEditing(null)} />}

      {groups.map(({ main, children }) => (
        <div className="category-group" key={main.id}>
          {editing?.row?.id === main.id ? (
            <Editor row={main} busy={busy} onSave={save} onCancel={() => setEditing(null)} />
          ) : (
            <Row row={main} main first={groups[0]?.main.id === main.id} last={groups[groups.length - 1]?.main.id === main.id} />
          )}
          {children.map((row, index) =>
            editing?.row?.id === row.id ? (
              <Editor key={row.id} row={row} busy={busy} onSave={save} onCancel={() => setEditing(null)} />
            ) : (
              <Row key={row.id} row={row} first={index === 0} last={index === children.length - 1} />
            )
          )}
          {editing && editing.row == null && editing.parentId === main.id ? (
            <Editor parentId={main.id} busy={busy} onSave={save} onCancel={() => setEditing(null)} />
          ) : (
            <button type="button" className="link-button add-sub" onClick={() => setEditing({ parentId: main.id })}>+ Add a subcategory to {main.label}</button>
          )}
        </div>
      ))}
      {rows && !groups.length && <p className="empty">No categories match.</p>}

      {dialogs.element}
      {merging && (
        <CategorySheet
          kind="LISTING"
          title={`Move everything in “${merging.label}” to…`}
          onClose={() => setMerging(null)}
          onPick={async (slug) => {
            const target = rows.find((row) => row.slug === slug);
            const source = merging;
            setMerging(null);
            if (!target || target.id === source.id) return;
            if (!(await dialogs.confirm(`Move ${source.listings} listings and ${source.needs} needs from “${source.label}” to “${target.label}”, then hide “${source.label}”?`))) return;
            run(() => api.adminMergeCategory(source.id, target.id, token), `“${source.label}” was merged into “${target.label}”.`);
          }}
        />
      )}
    </section>
  );
}
