import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Field, FormError, PasswordInput } from '../components/Ui';
import GoogleButton, { GOOGLE_CLIENT_ID } from '../components/GoogleButton';
import { Banner, Button, Icon } from '../components/ui/index.js';
import { useAuth } from '../context/AuthContext';
import { useForm } from '../hooks/useForm';
import { api, toFailure } from '../services/api';
import { SESSION_MESSAGE, failureCopy } from '../utils/messages';
import { ROLES } from '../utils/labels';
import { safeNext } from '../utils/redirect';
import { LIMITS, todayISO, validateLogin, validateRegister } from '../utils/validate';
import logoSvg from '../assets/InfyExchange-logo-v2.svg';

// Shown after sign-up. The owner is emailed (and gets a bell notice) for every enquiry.
const ENQUIRY_NOTICE = "We'll email you whenever someone enquires about your listings. If you don't see it in your inbox, check your spam folder.";

const REGISTER_FIELDS = ['name', 'email', 'password', 'confirm', 'role', 'joining_date'];

function BrandPanel({ register }) {
  return (
    <div className="au-brand">
      <Link className="au-logo" to="/">
        <span><img src={logoSvg} alt="" width="36" height="36" /></span>
        InfyExchange
      </Link>
      <div>
        <h2>The campus marketplace, run by trainees.</h2>
        <ul>
          <li><Icon name="shield" />Only verified email accounts can post or enquire.</li>
          <li><Icon name="lock" />Your phone and email stay hidden until you accept someone.</li>
          <li><Icon name="flag" />Admins review every report.</li>
        </ul>
        <div className="au-mobile-title">
          <strong>{register ? 'Join InfyExchange' : 'Welcome back'}</strong>
          <span>{register ? 'Create an account to post, enquire and chat with trainees on campus.' : 'Log in to post, enquire and chat with trainees on campus.'}</span>
        </div>
      </div>
    </div>
  );
}

export default function AuthPage({ register = false }) {
  const navigate = useNavigate();
  const { login, loginWithGoogle } = useAuth();
  const [params] = useSearchParams();
  // After logging in, go back to the page that sent the person here (only ever a path on this site).
  const next = safeNext(params.get('next'));
  // The same return path follows a switch between the two forms.
  const query = params.get('next') ? `?next=${encodeURIComponent(next)}` : '';
  const [googleBusy, setGoogleBusy] = useState(false);
  const [googleDown, setGoogleDown] = useState(false);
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
    // Enquiry emails are the ones people must not miss, and they can land in spam.
    navigate(next, register ? { state: { toast: { title: 'Account created', message: ENQUIRY_NOTICE } } } : undefined);
  });

  const continueWithGoogle = async (credential) => {
    setGoogleBusy(true);
    form.setFormError('');
    try {
      await loginWithGoogle(credential);
      navigate(next);
    } catch (err) {
      form.setFormError(failureCopy(toFailure(err), 'generic').text);
    } finally {
      setGoogleBusy(false);
    }
  };

  const busy = form.busy || googleBusy;
  const mismatch = !register && /invalid email or password/i.test(form.formError);

  return (
    <main className={`au${register ? ' au-register' : ''}`}>
      <BrandPanel register={register} />
      <div className="au-side">
        <form className="au-form" onSubmit={submit} noValidate>
          <div className="au-tabs">
            <Link to={`/login${query}`} aria-current={register ? undefined : 'page'}>Log in</Link>
            <Link to={`/register${query}`} aria-current={register ? 'page' : undefined}>Create account</Link>
          </div>
          <div className="au-titlebar">
            <h1>{register ? 'Create your account' : 'Welcome back'}</h1>
            {register && <Link className="au-mini-logo" to="/" aria-label="InfyExchange home"><img src={logoSvg} alt="" width="32" height="32" /></Link>}
          </div>
          {!register && <p className="au-lead">Log in to post, enquire and chat.</p>}
          {!register && expired && <p role="status" className="flash">{SESSION_MESSAGE}</p>}

          {GOOGLE_CLIENT_ID && (
            <>
              {googleDown ? (
                <p className="au-quiet">Google sign-in is not available right now. Use your email below.</p>
              ) : (
                <div className="au-google">
                  <GoogleButton
                    key={register ? 'signup' : 'login'}
                    text={register ? 'signup_with' : 'continue_with'}
                    onCredential={continueWithGoogle}
                    onError={() => setGoogleDown(true)}
                  />
                </div>
              )}
              <div className="au-or">or with email</div>
            </>
          )}

          {mismatch ? (
            <Banner tone="danger" action={<Link to="/forgot-password">Reset your password</Link>}>That email and password don't match.</Banner>
          ) : (
            <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
          )}

          {/* One block so the sign-up form can sit in two columns where there is room. */}
          <div className={register ? 'au-grid' : 'au-fields'}>
          {register && (
            <Field label="Full name" error={error('name')}>
              <input {...bind('name')} autoComplete="name" maxLength={LIMITS.name[1]} />
            </Field>
          )}

          <Field label="Email" error={error('email')}>
            <input {...bind('email')} type="email" autoComplete="email" placeholder="name@gmail.com" />
          </Field>

          <div className="au-field-row">
            {!register && <Link className="au-forgot" to="/forgot-password">Forgot password?</Link>}
            <Field label="Password" error={error('password')}>
              <PasswordInput {...bind('password')} autoComplete={register ? 'new-password' : 'current-password'} maxLength={LIMITS.password[1]} />
            </Field>
          </div>

          {register && (
            <>
              <Field label="Confirm password" error={error('confirm')}>
                <PasswordInput {...bind('confirm')} autoComplete="new-password" maxLength={LIMITS.password[1]} />
              </Field>

              <fieldset className="au-roles">
                <legend>Your role</legend>
                <div>
                  {ROLES.map((role) => (
                    <label key={role.value} title={role.option}>
                      <input type="radio" name="role" value={role.value} checked={values.role === role.value} onChange={() => form.set('role', role.value)} />
                      {values.role === role.value && <Icon name="check" size={16} />}
                      {role.label}
                    </label>
                  ))}
                </div>
                {error('role') && <small className="field-error" role="alert">{error('role')}</small>}
              </fieldset>

              <Field label="Date you joined Infosys" error={error('joining_date')}>
                <input {...bind('joining_date')} type="date" max={todayISO()} />
              </Field>
            </>
          )}
          </div>

          <Button type="submit" size="lg" fullWidth className="au-submit" loading={busy}>
            {form.busy ? (register ? 'Creating your account…' : 'Logging in…') : register ? 'Create account' : 'Log in'}
          </Button>

          <p className="au-switch">
            {register ? 'Already have an account?' : 'New here?'}{' '}
            <Link to={`${register ? '/login' : '/register'}${query}`}>{register ? 'Log in' : 'Create an account'}</Link>
          </p>
          <p className="au-legal">By continuing you agree to the community rules and <a href="/privacy.html">privacy notice</a>.</p>
        </form>
      </div>
    </main>
  );
}
