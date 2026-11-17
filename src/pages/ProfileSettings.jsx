import { useRef, useState } from 'react';
import { Avatar, Field, FormError, PasswordInput, PhoneField } from '../components/Ui';
import VerifyEmail from '../components/VerifyEmail';
import { useAuth } from '../context/AuthContext';
import { useForm } from '../hooks/useForm';
import { api, toFailure } from '../services/api';
import { failureCopy } from '../utils/messages';
import { IMAGE_TYPES, LIMITS, normalizePhone, validateNewPassword, validatePhoneOnly } from '../utils/validate';

const times = (n) => `${n} more ${n === 1 ? 'time' : 'times'}`;

/** The profile photo, with upload and remove. Falls back to initials everywhere when there is none. */
export function PhotoControl() {
  const { token, user, setUser } = useAuth();
  const input = useRef(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');

  const run = async (call) => {
    setBusy(true);
    setProblem('');
    try {
      setUser(await call());
    } catch (err) {
      setProblem(failureCopy(toFailure(err), 'save').text);
    } finally {
      setBusy(false);
    }
  };

  const pick = (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    // Same limits as the server, so a wrong file is explained before any upload.
    if (!IMAGE_TYPES.includes(file.type)) return setProblem('Choose a JPEG, PNG or WebP picture.');
    if (file.size > LIMITS.imageBytes) return setProblem('That picture is larger than 5 MB.');
    run(() => api.uploadAvatar(file, token));
  };

  return (
    <div className="photo-control">
      <Avatar src={user.avatar_url} name={user.name} className="large-avatar" />
      <input ref={input} type="file" accept={IMAGE_TYPES.join(',')} onChange={pick} hidden />
      <div className="button-row">
        <button type="button" className="outline compact" disabled={busy} onClick={() => input.current?.click()}>
          {busy ? 'Saving…' : user.avatar_url ? 'Change photo' : 'Add a photo'}
        </button>
        {user.avatar_url && (
          <button type="button" className="link-button" disabled={busy} onClick={() => run(() => api.deleteAvatar(token))}>Remove</button>
        )}
      </div>
      {problem && <small role="alert" className="field-error">{problem}</small>}
    </div>
  );
}

/** The phone number: the first one is free, then it can be changed twice. */
export function PhoneRow() {
  const { token, user, setUser } = useAuth();
  const [editing, setEditing] = useState(false);
  const [saved, setSaved] = useState('');
  const form = useForm({ phone: user.phone || '' }, validatePhoneOnly, ['phone']);
  const left = user.phone_edits_left;
  const canEdit = !user.phone || left > 0;

  const save = form.handleSubmit(async (values) => {
    const result = await api.updatePhone(normalizePhone(values.phone), token);
    setUser({ ...user, phone: result.phone, phone_edits_left: result.edits_left });
    setSaved(result.edits_left > 0 ? `Saved. You can change this ${times(result.edits_left)}.` : 'Saved. You have no changes left.');
    setEditing(false);
  });

  if (editing) {
    return (
      <form className="inline-editor" onSubmit={save} noValidate>
        <PhoneField {...form.bind('phone')} error={form.error('phone')} />
        <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
        <div className="button-row">
          <button className="primary compact" disabled={form.busy}>{form.busy ? 'Saving…' : 'Save number'}</button>
          <button type="button" className="outline compact" onClick={() => setEditing(false)} disabled={form.busy}>Cancel</button>
        </div>
      </form>
    );
  }

  return (
    <>
      <small>Phone</small>
      <p>
        {user.phone ? `+91 ${user.phone}` : 'Not added yet'}{' '}
        {canEdit && (
          <button type="button" className="link-button" onClick={() => { setSaved(''); setEditing(true); }}>
            {user.phone ? 'Change' : 'Add'}
          </button>
        )}
      </p>
      <small className="field-hint">
        {saved || (!user.phone
          ? 'We ask for it with your first post or enquiry. It is only shown to someone you are chatting with.'
          : left > 0
            ? `You can change it ${times(left)}.`
            : 'No changes left.')}
      </small>
    </>
  );
}

/** Change the password, or add a first one to an account that signs in with Google. */
export function PasswordCard() {
  const { token, user, setUser, replaceToken } = useAuth();
  const [open, setOpen] = useState(false);
  const [saved, setSaved] = useState('');
  const hasPassword = user.has_password;
  const form = useForm(
    { current_password: '', new_password: '', confirm: '' },
    (v) => validateNewPassword(v, hasPassword),
    ['current_password', 'new_password', 'confirm']
  );

  const save = form.handleSubmit(async (values) => {
    const data = await api.setPassword(
      { new_password: values.new_password, ...(hasPassword ? { current_password: values.current_password } : {}) },
      token
    );
    // Every other session is signed out; this one carries on with the new token.
    replaceToken(data.access_token);
    setUser({ ...user, has_password: true });
    setSaved(hasPassword ? 'Password changed. Other devices have been signed out.' : 'Password added. You can now log in with your email too.');
    setOpen(false);
  });

  return (
    <div className="panel settings-card">
      <h2>Signing in</h2>
      <p className="form-lead">{hasPassword ? 'You log in with your email and password.' : 'You sign in with Google. A password is optional.'}</p>
      {saved && <p role="status" className="flash">{saved}</p>}
      {!open ? (
        <button type="button" className="outline" onClick={() => { setSaved(''); setOpen(true); }}>
          {hasPassword ? 'Change password' : 'Add a password'}
        </button>
      ) : (
        <form onSubmit={save} noValidate>
          {hasPassword && (
            <Field label="Current password" error={form.error('current_password')}>
              <PasswordInput {...form.bind('current_password')} autoComplete="current-password" maxLength={LIMITS.password[1]} />
            </Field>
          )}
          <Field label="New password" error={form.error('new_password')} hint="At least 8 characters, with a letter and a number.">
            <PasswordInput {...form.bind('new_password')} autoComplete="new-password" maxLength={LIMITS.password[1]} />
          </Field>
          <Field label="Type it again" error={form.error('confirm')}>
            <PasswordInput {...form.bind('confirm')} autoComplete="new-password" maxLength={LIMITS.password[1]} />
          </Field>
          <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
          <div className="button-row">
            <button className="primary" disabled={form.busy}>{form.busy ? 'Saving…' : 'Save password'}</button>
            <button type="button" className="outline" onClick={() => setOpen(false)} disabled={form.busy}>Cancel</button>
          </div>
        </form>
      )}
    </div>
  );
}

/** Whether the address is confirmed, and the daily new-listings email. */
export function EmailCard() {
  const { token, user, setUser } = useAuth();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');

  const toggleDigest = async (event) => {
    const digest_opt_in = event.target.checked;
    setBusy(true);
    setProblem('');
    try {
      setUser(await api.updateProfile({ digest_opt_in }, token));
    } catch (err) {
      setProblem(failureCopy(toFailure(err), 'save').text);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="panel settings-card">
      <h2>Email</h2>
      {user.email_verified !== false ? (
        <p className="form-lead">{user.email} is confirmed.</p>
      ) : (
        <VerifyEmail reason="You need a confirmed email address to post or send enquiries." />
      )}
      <label className="check-row">
        <input type="checkbox" checked={user.digest_opt_in} onChange={toggleDigest} disabled={busy} />
        <span>
          Email me new listings, at most once a day
          <small>Only sent on days with something new. You can stop it here or from the email.</small>
        </span>
      </label>
      {problem && <p role="alert" className="error">{problem}</p>}
    </div>
  );
}
