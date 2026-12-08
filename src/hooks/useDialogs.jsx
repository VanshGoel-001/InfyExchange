import { useState } from 'react';
import ConfirmDialog from '../components/ConfirmDialog';
import { Field } from '../components/Ui';

function Asking({ request, onDone }) {
  const { kind, message, initial, confirmLabel, tone, min, max } = request;
  const [text, setText] = useState(initial ?? '');
  const [first, ...rest] = String(message).split('\n');
  const value = text.trim();
  const wrong = kind === 'prompt' && ((min && value.length < min) || (max && value.length > max));
  return (
    <ConfirmDialog
      title={first}
      body={rest.join('\n').trim() || undefined}
      confirmLabel={confirmLabel ?? 'Confirm'}
      tone={tone}
      disabled={wrong}
      onCancel={() => onDone(kind === 'prompt' ? null : false)}
      onConfirm={() => onDone(kind === 'prompt' ? value : true)}
    >
      {kind === 'prompt' && (
        <Field label={min ? `Your answer (${min} to ${max} characters)` : 'Your answer'}>
          <textarea value={text} maxLength={max} rows={3} onChange={(e) => setText(e.target.value)} />
        </Field>
      )}
    </ConfirmDialog>
  );
}

/**
 * Drop-in replacements for window.confirm and window.prompt that match the design:
 *   if (!(await dialogs.confirm('Hide this area?'))) return;
 *   const reason = await dialogs.prompt('Why?', '', { min: 3, max: 200 });   // null when cancelled
 * Render `dialogs.element` once in the component.
 */
export function useDialogs() {
  const [request, setRequest] = useState(null);
  const ask = (options) => new Promise((resolve) => setRequest({ ...options, resolve }));
  return {
    confirm: (message, options = {}) => ask({ kind: 'confirm', message, ...options }),
    prompt: (message, initial = '', options = {}) => ask({ kind: 'prompt', message, initial, ...options }),
    element: request && (
      <Asking
        request={request}
        onDone={(answer) => {
          setRequest(null);
          request.resolve(answer);
        }}
      />
    ),
  };
}
