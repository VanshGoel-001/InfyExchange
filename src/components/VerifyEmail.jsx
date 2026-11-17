import { useState } from 'react';
import { Field, FormError } from './Ui';
import { useAuth } from '../context/AuthContext';
import { useForm } from '../hooks/useForm';
import { api, safe } from '../services/api';
import { failureCopy } from '../utils/messages';

const validateCode = (v) => (/^[0-9]{6}$/.test(v.code.trim()) ? {} : { code: 'Enter the 6-digit code from the email.' });

/**
 * Confirm the logged-in member's address with an emailed 6-digit code. Shown in place of the posting form and
 * the enquiry box until the address is confirmed. The code is only sent when the person asks for it.
 */
export default function VerifyEmail({ reason = 'Confirm your email address to continue.' }) {
  const { token, user, setUser } = useAuth();
  const [sent, setSent] = useState(false);
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState('');
  const form = useForm({ code: '' }, validateCode, ['code']);

  const sendCode = async () => {
    setSending(true);
    setProblem('');
    const result = await safe(api.sendVerification(token));
    setSending(false);
    if (result.ok) {
      if (result.data.verified) setUser(await api.me(token));
      else setSent(true);
      return;
    }
    // "A code was sent less than a minute ago" means one is on its way: let them type it.
    if (result.error?.kind === 'limited') setSent(true);
    setProblem(failureCopy(result.error, 'enquiry').text);
  };

  const confirm = form.handleSubmit(async (values) => {
    setUser(await api.verifyEmail(values.code.trim(), token));
  });

  return (
    <div className="verify-email">
      <h2>Confirm your email</h2>
      <p>
        {reason} We will send a 6-digit code to <b>{user.email}</b>.
      </p>
      {!sent ? (
        <button type="button" className="primary" onClick={sendCode} disabled={sending} aria-busy={sending}>
          {sending ? 'Sending…' : 'Send me the code'}
        </button>
      ) : (
        <form onSubmit={confirm} noValidate>
          <Field label="6-digit code" error={form.error('code')} hint="Check your inbox, and the spam folder. The code works for 10 minutes.">
            <input {...form.bind('code')} inputMode="numeric" autoComplete="one-time-code" maxLength={6} />
          </Field>
          <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
          <div className="button-row">
            <button className="primary" disabled={form.busy} aria-busy={form.busy}>{form.busy ? 'Checking…' : 'Confirm'}</button>
            <button type="button" className="outline" onClick={sendCode} disabled={sending}>{sending ? 'Sending…' : 'Send a new code'}</button>
          </div>
        </form>
      )}
      {problem && <p role="alert" className="error">{problem}</p>}
    </div>
  );
}
