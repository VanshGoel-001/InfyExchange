import { useState } from 'react';
import ConfirmDialog from '../components/ConfirmDialog';
import { Field } from '../components/Ui';

function Asking({ request, onDone }) {
  const { kind, message, initial, confirmLabel, tone, min, max, choices } = request;
  const [text, setText] = useState(initial ?? '');
  const [picked, setPicked] = useState(null);
  const [first, ...rest] = String(message).split('\n');
  const value = text.trim();
  const wrong = (kind === 'prompt' && ((min && value.length < min) || (max && value.length > max))) || (kind === 'choose' && picked === null);
  const answer = { prompt: value, choose: picked, confirm: true }[kind];
  return (
    <ConfirmDialog
      title={first}
      body={rest.join('\n').trim() || undefined}
      confirmLabel={confirmLabel ?? 'Confirm'}
      tone={tone}
      disabled={wrong}
      onCancel={() => onDone(kind === 'confirm' ? false : null)}
      onConfirm={() => onDone(answer)}
    >
      {kind === 'prompt' && (
        <Field label={min ? `Your answer (${min} to ${max} characters)` : 'Your answer'}>
          <textarea value={text} maxLength={max} rows={3} onChange={(e) => setText(e.target.value)} />
        </Field>
      )}
      {kind === 'choose' && (
        <fieldset className="me-reasons">
          {choices.map((choice) => (
            <label key={choice.value}>
              <input type="radio" name="choose" checked={picked === choice.value} onChange={() => setPicked(choice.value)} />
              {choice.label}
            </label>
          ))}
        </fieldset>
      )}
    </ConfirmDialog>
  );
}

/**
 * Drop-in replacements for window.confirm and window.prompt that match the design:
 *   if (!(await dialogs.confirm('Hide this area?'))) return;
 *   const reason = await dialogs.prompt('Why?', '', { min: 3, max: 200 });   // null when cancelled
 *   const id = await dialogs.choose('Which one?', [{ value: 1, label: 'First' }]);  // null when cancelled
 * Render `dialogs.element` once in the component.
 */
export function useDialogs() {
  const [request, setRequest] = useState(null);
  const ask = (options) => new Promise((resolve) => setRequest({ ...options, resolve }));
  return {
    confirm: (message, options = {}) => ask({ kind: 'confirm', message, ...options }),
    prompt: (message, initial = '', options = {}) => ask({ kind: 'prompt', message, initial, ...options }),
    choose: (message, choices, options = {}) => ask({ kind: 'choose', message, choices, ...options }),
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
