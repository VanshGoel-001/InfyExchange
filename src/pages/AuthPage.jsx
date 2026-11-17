import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Header, Footer } from '../components/Layout';
import { Field, FormError, PasswordInput } from '../components/Ui';
import GoogleButton, { GOOGLE_CLIENT_ID } from '../components/GoogleButton';
import { useAuth } from '../context/AuthContext';
import { useForm } from '../hooks/useForm';
import { api, toFailure } from '../services/api';
import { failureCopy } from '../utils/messages';
import { ROLES } from '../utils/labels';
import { SESSION_MESSAGE } from '../utils/messages';
import { safeNext } from '../utils/redirect';
import { LIMITS, todayISO, validateLogin, validateRegister } from '../utils/validate';

const REGISTER_FIELDS = ['name', 'email', 'password', 'confirm', 'role', 'joining_date'];

export default function AuthPage({ register = false }) {
  const navigate = useNavigate();
  const { login, loginWithGoogle } = useAuth();
  const [params] = useSearchParams();
  // After logging in, go back to the page that sent the person here (only ever a path on this site).
  const next = safeNext(params.get('next'));
  const [googleBusy, setGoogleBusy] = useState(false);
  // Set when a logged-in session ran out; shown once.
  const [expired] = useState(() => {
    try {
      const flag = sessionStorage.getItem('infy_expired');
      sessionStorage.removeItem('infy_expired');
      return Boolean(flag);
    } catch {
      return false;
    }
  });

  const form = useForm(
    { name: '', email: '', password: '', confirm: '', role: '', joining_date: '' },
    register ? validateRegister : validateLogin,
    // Login failures ("Invalid email or password") belong to the form, not to one field.
    register ? REGISTER_FIELDS : []
  );
  const { values, bind, error } = form;

  const submit = form.handleSubmit(async () => {
    const email = values.email.trim().toLowerCase();
    if (register) {
      await api.register({
        name: values.name.trim(),
        email,
        password: values.password,
        role: values.role,
        joining_date: values.joining_date,
      });
    }
    await login({ email, password: values.password });
    // Only what is true: the account exists and they are logged in. Posting needs a confirmed address.
    navigate(next, register ? { state: { toast: { title: 'Account created', message: "You're logged in. Before your first post or enquiry we'll ask you to confirm your email with a code." } } } : undefined);
  });

  const continueWithGoogle = async (credential) => {
    setGoogleBusy(true);
    form.setFormError('');
    try {
      const profile = await loginWithGoogle(credential);
      const first = profile.name.split(' ')[0];
      navigate(next, { state: { toast: { title: `Welcome, ${first}`, message: "You're signed in with Google." } } });
    } catch (err) {
      form.setFormError(failureCopy(toFailure(err), 'generic').text);
    } finally {
      setGoogleBusy(false);
    }
  };

  const busy = form.busy || googleBusy;

  return (
    <>
      <Header />
      <div className="auth">
        <section>
          <h1>{register ? 'Join InfyExchange' : 'Welcome back'}</h1>
          {!register && <p>Log in to see your listings, needs and enquiries from other trainees.</p>}
          {!register && expired && <p role="status" className="flash">{SESSION_MESSAGE}</p>}
        </section>

        <form className="auth-card" onSubmit={submit} noValidate>
          <h2>{register ? 'Create your account' : 'Log in'}</h2>

          {GOOGLE_CLIENT_ID && (
            <>
              <GoogleButton
                key={register ? 'signup' : 'login'}
                text={register ? 'signup_with' : 'signin_with'}
                onCredential={continueWithGoogle}
                onError={form.setFormError}
              />
              <div className="or-divider"><span>or use your email</span></div>
            </>
          )}

          <div className={register ? 'auth-grid' : ''}>
            {register && (
              <Field label="Full name" error={error('name')}>
                <input {...bind('name')} autoComplete="name" maxLength={LIMITS.name[1]} />
              </Field>
            )}

            <Field label="Email" error={error('email')}>
              <input {...bind('email')} type="email" autoComplete="email" />
            </Field>

            <Field label="Password" error={error('password')}>
              <PasswordInput
                {...bind('password')}
                autoComplete={register ? 'new-password' : 'current-password'}
                maxLength={LIMITS.password[1]}
              />
            </Field>

            {register && (
              <>
                <Field label="Confirm password" error={error('confirm')}>
                  <PasswordInput {...bind('confirm')} autoComplete="new-password" maxLength={LIMITS.password[1]} />
                </Field>

                <Field label="Your role" error={error('role')}>
                  <select {...bind('role')}>
                    <option value="" disabled />
                    {ROLES.map((role) => (
                      <option key={role.value} value={role.value}>{role.option}</option>
                    ))}
                  </select>
                </Field>

                <Field label="Date you joined Infosys" error={error('joining_date')}>
                  <input {...bind('joining_date')} type="date" max={todayISO()} />
                </Field>
              </>
            )}
          </div>

          {!register && <p className="forgot-link"><Link to="/forgot-password">Forgot your password?</Link></p>}

          <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>

          <button className="primary auth-submit" disabled={busy} aria-busy={busy}>
            {form.busy ? (register ? 'Creating your account…' : 'Logging in…') : register ? 'Create account' : 'Log in'}
          </button>

          <p className="switch">
            {register ? 'Already have an account?' : 'New to InfyExchange?'}{' '}
            <Link to={register ? '/login' : '/register'}>{register ? 'Log in' : 'Create an account'}</Link>
          </p>
        </form>
      </div>
      <Footer />
    </>
  );
}
