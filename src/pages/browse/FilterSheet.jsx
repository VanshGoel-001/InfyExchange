import { useEffect, useRef, useState } from 'react';
import { Button, FilterChip, Icon } from '../../components/ui/index.js';
import { useLoad } from '../../hooks/useLoad';
import { api } from '../../services/api';
import Filters from './Filters';
import { filtersOf, usableFacets, withChanges } from './filterState';

/**
 * Phones and tablets: filters in a bottom sheet. Changes stay inside the sheet until "Show … listings";
 * closing discards them. A native modal <dialog> gives the focus trap, Esc and the backdrop.
 */
export default function FilterSheet({ params, areaLoad, sorts, onApply, onClose }) {
  const dialog = useRef(null);
  const [staged, setStaged] = useState(() => new URLSearchParams(params));
  // Count a moment after the last change, so dragging the price does not send a request per step.
  const [counted, setCounted] = useState(staged);
  useEffect(() => {
    const timer = setTimeout(() => setCounted(staged), 300);
    return () => clearTimeout(timer);
  }, [staged]);
  const facets = usableFacets(useLoad(() => api.listingFacets(filtersOf(counted)), [counted.toString()]));

  useEffect(() => {
    const el = dialog.current;
    el.showModal();
    return () => el.close();
  }, []);

  const set = (changes) => setStaged((current) => withChanges(current, changes));
  const reset = () => setStaged(new URLSearchParams(params.get('sort') ? { sort: params.get('sort') } : {}));
  const total = facets ? facets.total : null;

  return (
    <dialog
      ref={dialog}
      className="br-sheet"
      aria-labelledby="br-sheet-title"
      onCancel={(e) => { e.preventDefault(); onClose(); }}
      onClick={(e) => e.target === dialog.current && onClose()}
    >
      <div className="br-sheet-in">
        <div className="br-handle" aria-hidden="true" />
        <div className="br-sheet-head">
          <h2 id="br-sheet-title">Filters</h2>
          <button type="button" className="br-reset" onClick={reset}>Reset</button>
          <button type="button" className="br-sheet-close" aria-label="Close filters" onClick={onClose}><Icon name="x" /></button>
        </div>
        <div className="br-sheet-body">
          <Filters chips params={staged} set={set} areaLoad={areaLoad} facets={facets} />
          <div className="br-chipgroup">
            <h3>Sort</h3>
            <div className="br-chips">
              {sorts.map(([value, label, isDefault]) => (
                <FilterChip key={value} selected={(staged.get('sort') || '') === (isDefault ? '' : value)} onClick={() => set({ sort: isDefault ? '' : value })}>{label}</FilterChip>
              ))}
            </div>
          </div>
        </div>
        <div className="br-sheet-foot">
          <Button size="lg" fullWidth onClick={() => onApply(staged)}>
            {total === null ? 'Show listings' : `Show ${total} ${total === 1 ? 'listing' : 'listings'}`}
          </Button>
        </div>
      </div>
    </dialog>
  );
}
