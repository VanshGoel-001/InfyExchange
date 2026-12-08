import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Field, FormError, PasswordInput } from '../components/Ui';
import Logo from '../components/shell/Logo';
import { Banner, Button } from '../components/ui/index.js';
import { useForm } from '../hooks/useForm';
import { api, safe } from '../services/api';
import { failureCopy } from '../utils/messages';
import { LIMITS, validateForgot, validateReset } from '../utils/validate';
import logoSvg from '../assets/InfyExchange-logo-v2.svg';

function Steps({ step }) {
  return (
    <>
      <div className="au-steps" aria-hidden="true"><span className="is-done" /><span className={step === 2 ? 'is-done' : ''} /></div>
      <span className="au-step">STEP {step} OF 2</span>
    </>
  );
}

// Keyed by the address, so choosing a different email starts this step empty.
function CodeStep({ email, onBack }) {
  const navigate = useNavigate();
  const reset = useForm({ code: '', new_password: '', confirm: '' }, validateReset, ['code', 'new_password', 'confirm']);

  const save = reset.handleSubmit(async (values) => {
    await api.resetPassword({ email, code: values.code.trim(), new_password: values.new_password });
    navigate('/login', { state: { toast: { title: 'Password changed', message: 'Log in with your new password.' } } });
  });

  return (
    <form className="au-card" onSubmit={save} noValidate>
      <Steps step={2} />
      <h1>Enter the code</h1>
      <p>If <b>{email}</b> has an account, a code is on its way. Check your inbox and the spam folder. It works for 10 minutes.</p>
      <Field label="6-digit code" error={reset.error('code')}>
        <input {...reset.bind('code')} inputMode="numeric" autoComplete="one-time-code" maxLength={6} />
      </Field>
      <Field label="New password" error={reset.error('new_password')} hint="At least 8 characters, with a letter and a number.">
        <PasswordInput {...reset.bind('new_password')} autoComplete="new-password" maxLength={LIMITS.password[1]} />
      </Field>
      <Field label="Type it again" error={reset.error('confirm')}>
        <PasswordInput {...reset.bind('confirm')} autoComplete="new-password" maxLength={LIMITS.password[1]} />
      </Field>
      <FormError failure={reset.failure} onRetry={reset.resubmit}>{reset.formError}</FormError>
      <Button type="submit" size="lg" fullWidth loading={reset.busy}>{reset.busy ? 'Saving…' : 'Change password'}</Button>
      <p className="au-back"><button type="button" className="link-button" onClick={onBack}>Use a different email</button></p>
    </form>
  );
}

/**
 * Forgotten password: the email first, then the 6-digit code and a new password on the same page.
 * Nothing secret is ever in the address bar.
 */
export function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const ask = useForm({ email: '' }, validateForgot, ['email']);

  const sendCode = ask.handleSubmit(async (values) => {
    const address = values.email.trim().toLowerCase();
    await api.forgotPassword(address);
    setEmail(address);
  });

  return (
    <main className="au-center">
      <Logo />
      <div className="au-stage">
        {!email ? (
          <form className="au-card" onSubmit={sendCode} noValidate>
            <Steps step={1} />
            <h1>Reset your password</h1>
            <p>Enter the email you signed up with. We'll send a 6-digit code.</p>
            <Field label="Email" error={ask.error('email')}>
              <input {...ask.bind('email')} type="email" autoComplete="email" />
            </Field>
            <FormError failure={ask.failure} onRetry={ask.resubmit}>{ask.formError}</FormError>
            <Button type="submit" size="lg" fullWidth loading={ask.busy}>{ask.busy ? 'Sending…' : 'Email me a code'}</Button>
            <p className="au-back">Remembered it? <Link to="/login">Back to log in</Link></p>
          </form>
        ) : (
          <CodeStep key={email} email={email} onBack={() => setEmail('')} />
        )}
      </div>
    </main>
  );
}

/** Reached from the link in the daily email. One press stops it; opening the page alone changes nothing. */
export function UnsubscribePage() {
  const [params] = useSearchParams();
  const token = params.get('token') || '';
  const [state, setState] = useState({ busy: false, done: false, problem: '' });

  const stop = async () => {
    setState({ busy: true, done: false, problem: '' });
    const result = await safe(api.unsubscribe(token));
    setState(result.ok ? { busy: false, done: true, problem: '' } : { busy: false, done: false, problem: failureCopy(result.error, 'save').text });
  };

  return (
    <main className="au-center">
      <div className="au-stage">
        <div className="sys">
          <img src={logoSvg} alt="InfyExchange" width="56" height="56" />
          <h1>Stop the daily digest?</h1>
          <p>You'll still get emails about your own enquiries and deals. You can turn the digest back on in Settings.</p>
          {!state.done && (
            <div className="sys-actions">
              <Button onClick={stop} loading={state.busy} disabled={!token}>{state.busy ? 'Stopping…' : 'Stop these emails'}</Button>
              <Button variant="tertiary" to="/">Keep them</Button>
            </div>
          )}
          {state.done && (
            <>
              <Banner tone="success" title="Done">You will no longer get the daily email.</Banner>
              <Button variant="secondary" to="/">Go to home</Button>
            </>
          )}
          {!token && <Banner tone="danger">This link is not complete. You can turn the emails off from your profile.</Banner>}
          {state.problem && <Banner tone="danger">{state.problem}</Banner>}
        </div>
      </div>
    </main>
  );
}
