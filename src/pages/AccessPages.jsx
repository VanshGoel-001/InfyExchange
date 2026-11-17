import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Header, Footer } from '../components/Layout';
import { Field, FormError, PasswordInput } from '../components/Ui';
import { useForm } from '../hooks/useForm';
import { api, safe } from '../services/api';
import { failureCopy } from '../utils/messages';
import { LIMITS, validateForgot, validateReset } from '../utils/validate';

/**
 * Forgotten password: the email first, then the 6-digit code and a new password on the same page.
 * Nothing secret is ever in the address bar.
 */
export function ForgotPasswordPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const ask = useForm({ email: '' }, validateForgot, ['email']);
  const reset = useForm({ code: '', new_password: '', confirm: '' }, validateReset, ['code', 'new_password', 'confirm']);

  const sendCode = ask.handleSubmit(async (values) => {
    const address = values.email.trim().toLowerCase();
    await api.forgotPassword(address);
    setEmail(address);
  });

  const save = reset.handleSubmit(async (values) => {
    await api.resetPassword({ email, code: values.code.trim(), new_password: values.new_password });
    navigate('/login', { state: { toast: { title: 'Password changed', message: 'Log in with your new password.' } } });
  });

  return (
    <>
      <Header />
      <div className="auth">
        <section>
          <h1>Forgot your password?</h1>
          <p>We will email you a 6-digit code to choose a new one.</p>
        </section>

        {!email ? (
          <form className="auth-card" onSubmit={sendCode} noValidate>
            <h2>Reset your password</h2>
            <Field label="Email" error={ask.error('email')}>
              <input {...ask.bind('email')} type="email" autoComplete="email" />
            </Field>
            <FormError failure={ask.failure} onRetry={ask.resubmit}>{ask.formError}</FormError>
            <button className="primary auth-submit" disabled={ask.busy} aria-busy={ask.busy}>{ask.busy ? 'Sending…' : 'Email me a code'}</button>
            <p className="switch"><Link to="/login">Back to login</Link></p>
          </form>
        ) : (
          <form className="auth-card" onSubmit={save} noValidate>
            <h2>Enter the code</h2>
            <p className="form-lead">
              If <b>{email}</b> has an account, a code is on its way. Check your inbox and the spam folder. It works for 10 minutes.
            </p>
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
            <button className="primary auth-submit" disabled={reset.busy} aria-busy={reset.busy}>{reset.busy ? 'Saving…' : 'Change password'}</button>
            <p className="switch">
              <button type="button" className="link-button" onClick={() => setEmail('')}>Use a different email</button>
            </p>
          </form>
        )}
      </div>
      <Footer />
    </>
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
    <>
      <Header />
      <main className="wide">
        <div className="page-status">
          <h1>Daily email</h1>
          {state.done ? (
            <p role="status">You will no longer get the daily email. You can turn it back on from your profile.</p>
          ) : (
            <>
              <p>Stop the daily email about new listings?</p>
              <button type="button" className="primary" onClick={stop} disabled={state.busy || !token}>{state.busy ? 'Stopping…' : 'Stop these emails'}</button>
              {!token && <p role="alert" className="error">This link is not complete. You can turn the emails off from your profile.</p>}
              {state.problem && <p role="alert" className="error">{state.problem}</p>}
            </>
          )}
          <Link className="outline" to="/">Go to home</Link>
        </div>
      </main>
    </>
  );
}
