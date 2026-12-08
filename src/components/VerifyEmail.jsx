import { useState } from 'react';
import { Field, FormError } from './Ui';
import { Button, Icon } from './ui/index.js';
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
    <div className="ve">
      <span className="sys-icon"><Icon name="mail" size={24} /></span>
      <h2>{sent ? 'Check your email' : 'Confirm your email'}</h2>
      <p>
        {sent ? <>We sent a 6-digit code to <b>{user.email}</b>. It works for 10 minutes; check the spam folder too.</>
          : <>{reason} We will send a 6-digit code to <b>{user.email}</b>.</>}
      </p>
      {!sent ? (
        <Button onClick={sendCode} loading={sending}>{sending ? 'Sending…' : 'Send me the code'}</Button>
      ) : (
        <form onSubmit={confirm} noValidate>
          <Field label="6-digit code" error={form.error('code')}>
            <input {...form.bind('code')} inputMode="numeric" autoComplete="one-time-code" maxLength={6} />
          </Field>
          <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
          <div className="sys-actions">
            <Button type="submit" loading={form.busy}>{form.busy ? 'Checking…' : 'Confirm'}</Button>
            <Button variant="tertiary" onClick={sendCode} disabled={sending}>{sending ? 'Sending…' : 'Send a new code'}</Button>
          </div>
        </form>
      )}
      {problem && <p role="alert" className="error">{problem}</p>}
    </div>
  );
}
