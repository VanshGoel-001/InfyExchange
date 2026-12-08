import { useEffect, useRef } from 'react';
import { Button } from './ui/index.js';

/**
 * Replaces window.confirm: says what will happen before it does. A native modal <dialog> traps focus and
 * closes on Esc. Pass `children` for extra controls (for example a reason box).
 */
export default function ConfirmDialog({ title, body, confirmLabel = 'Confirm', tone = 'primary', busy, disabled, onConfirm, onCancel, children }) {
  const dialog = useRef(null);
  useEffect(() => {
    const el = dialog.current;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog ref={dialog} className="cd" aria-labelledby="cd-title" onCancel={(e) => { e.preventDefault(); onCancel(); }} onClick={(e) => e.target === dialog.current && onCancel()}>
      <form className="cd-in" onSubmit={(e) => { e.preventDefault(); onConfirm(); }} noValidate>
        <h2 id="cd-title">{title}</h2>
        {body && <p>{body}</p>}
        {children}
        <div className="cd-actions">
          <Button variant="tertiary" onClick={onCancel} disabled={busy}>Cancel</Button>
          <Button type="submit" variant={tone} loading={busy} disabled={disabled}>{confirmLabel}</Button>
        </div>
      </form>
    </dialog>
  );
}
