import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Check, CircleCheck, ClipboardList, Dumbbell, Eye, EyeOff, Handshake, MessageCircleQuestion, MessageSquare, Package, Plus, Search, Trophy, X } from 'lucide-react';
import { InlineError } from './Section';
import { initials } from '../utils/labels';
import { LIMITS, normalizePhone } from '../utils/validate';

const BANNER_ART = { need: [MessageCircleQuestion, Search, Package], activity: [ClipboardList, Handshake, MessageSquare], sports: [Trophy, Dumbbell, Package] };

export function Banner({ title, subtitle, kind = 'sports', action, to }) {
  return (
    <section className={`banner ${kind}`}>
      <div>
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </div>
      <div className="banner-art" aria-hidden="true">{(BANNER_ART[kind] ?? BANNER_ART.sports).map((Icon, i) => <Icon key={i} />)}</div>
      {action && (
        <div className="banner-action">
          <b>{kind === 'need' ? "Can't find what you need?" : 'Give your sports gear a second home.'}</b>
          <Link className="primary" to={to}>
            <Plus /> {action}
          </Link>
        </div>
      )}
    </section>
  );
}

/** A small coloured badge. `tone` is one of: blue, pink, purple, green, status, pending. */
export function Pill({ tone = 'blue', children }) {
  return <span className={`pill ${tone}`}>{children}</span>;
}

/** Label + control + message in one place, so every form reads and reports errors the same way. */
export function Field({ label, error, hint, required, children }) {
  return (
    <label className={`form-field${error ? ' has-error' : ''}`}>
      <span className="field-label">
        {label}
        {required && <abbr title="required" aria-hidden="true"> *</abbr>}
      </span>
      {children}
      {error ? (
        <small className="field-error" role="alert">{error}</small>
      ) : (
        hint && <small className="field-hint">{hint}</small>
      )}
    </label>
  );
}

/** A member's photo, or their initials when they have none. `className` sets the size and shape. */
export function Avatar({ src, name, className = 'avatar' }) {
  return <span className={`${className}${src ? ' has-photo' : ''}`}>{src ? <img src={src} alt="" loading="lazy" /> : initials(name)}</span>;
}

/**
 * Indian mobile number with a fixed +91. Spread a form's bind('phone') into it. It stays quiet while the person
 * types: the hint appears with the first digit, a tick when the number is complete, an error only after they leave.
 */
export function PhoneField({ error, label = 'Phone number', ...input }) {
  const valid = /^[6-9][0-9]{9}$/.test(normalizePhone(input.value));
  return (
    <Field label={label} required error={error} hint={input.value ? 'Use a number you answer. It helps deals close faster.' : undefined}>
      <span className="phone-input">
        <span aria-hidden="true">+91</span>
        <input {...input} type="tel" inputMode="tel" autoComplete="tel-national" maxLength={LIMITS.phoneInput} placeholder="10-digit mobile number" />
        {valid && !error && <Check className="phone-ok" aria-label="Looks right" />}
      </span>
    </Field>
  );
}

/** Password input with a show/hide toggle that sits inside the box and never overlaps the text. */
export function PasswordInput({ autoComplete, ...props }) {
  const [visible, setVisible] = useState(false);
  return (
    <span className="input-wrap">
      <input {...props} type={visible ? 'text' : 'password'} autoComplete={autoComplete} />
      <button
        type="button"
        className="eye"
        aria-label={visible ? 'Hide password' : 'Show password'}
        aria-pressed={visible}
        onClick={() => setVisible((current) => !current)}
      >
        {visible ? <EyeOff /> : <Eye />}
      </button>
    </span>
  );
}

// What went wrong with a submit. `failure` ({ text, action }) is a failed request: one line and a Retry next to the
// button. Plain children are a problem with what was typed, which the person fixes themselves.
export function FormError({ children, failure, onRetry }) {
  if (failure) return <InlineError text={failure.text} action={failure.action} onRetry={onRetry} />;
  return children ? <p role="alert" className="error">{children}</p> : null;
}

/** One-time success message handed over by the previous page: navigate(path, { state: { notice } }). */
export function Flash({ children }) {
  const { state } = useLocation();
  // `children`: optional next steps shown after the message (e.g. links back to Home after posting).
  return state?.notice ? <p role="status" className="flash">{state.notice}{children && <> {children}</>}</p> : null;
}

const TOAST_MS = 12000;

/**
 * A floating confirmation handed over by the previous page:
 *   navigate(path, { state: { toast: { title, message } } })
 * It slides in, counts down on a thin bar (hovering or focusing it pauses the countdown), and can be closed.
 * The history entry is cleared so a page refresh does not show it again.
 * Mounted once, above the routes (App.jsx): inside a page it was lost whenever that page's header remounted.
 */
export function Toast() {
  const { state, pathname } = useLocation();
  const navigate = useNavigate();
  const [toast, setToast] = useState(null);

  useEffect(() => {
    if (!state?.toast) return;
    setToast({ ...state.toast, id: Date.now() });
    navigate(pathname, { replace: true, state: null });
  }, [state, pathname, navigate]);

  if (!toast) return null;
  const close = () => setToast(null);
  return (
    <div className="toast" role="status" aria-live="polite" key={toast.id}>
      <CircleCheck className="toast-icon" aria-hidden="true" />
      <div className="toast-body">
        <strong>{toast.title}</strong>
        <p>{toast.message}</p>
      </div>
      <button type="button" className="toast-close" aria-label="Dismiss message" onClick={close}>
        <X aria-hidden="true" />
      </button>
      <span className="toast-timer" style={{ animationDuration: `${TOAST_MS}ms` }} onAnimationEnd={close} />
    </div>
  );
}

const LISTING_TIPS = [
  'Add clear, real photos of the item',
  'Describe its condition honestly',
  'Set a fair price',
  'Say where and when it can be picked up',
  'Be respectful to fellow trainees',
];

const NEED_TIPS = [
  'Say exactly what you are looking for',
  'Mention whether you want to buy, rent or borrow it',
  'For rent or borrow, say how long you need it',
  'Add your budget if you have one',
  'Say where you can pick it up',
  'Add specifics such as brand or size',
];

export function TipBox({ listing = false }) {
  return (
    <div className="tipbox">
      <h3>{listing ? 'Tips for a good listing' : 'Tips for a good need'}</h3>
      {(listing ? LISTING_TIPS : NEED_TIPS).map((tip) => (
        <p key={tip}>
          <Check aria-hidden="true" /> {tip}
        </p>
      ))}
    </div>
  );
}
