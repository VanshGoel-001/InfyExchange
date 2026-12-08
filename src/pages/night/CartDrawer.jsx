import { useEffect, useRef, useState } from 'react';
import { PhoneField } from '../../components/Ui';
import VerifyEmail from '../../components/VerifyEmail';
import { Banner, Button, Icon } from '../../components/ui/index.js';
import { useAuth } from '../../context/AuthContext';
import { api, safe } from '../../services/api';
import { formatRupees } from '../../utils/labels';
import { normalizePhone, phoneProblem } from '../../utils/validate';
import { removeFromCart, useCart } from './cart';

/** "Your order": review the lines and send one enquiry to each seller. Money changes hands at the door. */
export default function CartDrawer({ onClose }) {
  const lines = useCart();
  const { token, user, refreshUser } = useAuth();
  const dialog = useRef(null);
  const [phone, setPhone] = useState('');
  const [phoneError, setPhoneError] = useState('');
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState([]);
  const [problems, setProblems] = useState({});
  const needsPhone = Boolean(user) && !user.phone;
  const total = lines.reduce((sum, line) => sum + line.price, 0);

  useEffect(() => {
    const el = dialog.current;
    el.showModal();
    return () => el.close();
  }, []);

  const send = async (event) => {
    event.preventDefault();
    if (needsPhone && phoneProblem(phone)) {
      setPhoneError(phoneProblem(phone));
      return;
    }
    setPhoneError('');
    setBusy(true);
    setProblems({});
    // One at a time: a line that fails stays in the order with its reason, the rest go through.
    for (const line of lines) {
      const result = await safe(api.createInterest(
        line.id,
        { message: `Night cravings: I would like “${line.title}”. I will pay when I get there.`.slice(0, 500), ...(needsPhone ? { phone: normalizePhone(phone) } : {}) },
        token,
        line.key
      ));
      if (result.ok) {
        setSent((current) => [...current, line.title]);
        removeFromCart(line.id);
      } else {
        const reason = result.error?.kind === 'limited' ? 'Too many at once. Send the rest in a minute.' : result.error?.message || 'This one could not be sent.';
        setProblems((current) => ({ ...current, [line.id]: reason }));
        if (result.error?.kind === 'limited') break;
      }
    }
    setBusy(false);
    if (needsPhone) refreshUser().catch(() => {});
  };

  return (
    <dialog ref={dialog} className="nc-drawer" aria-labelledby="nc-order" onCancel={(e) => { e.preventDefault(); onClose(); }} onClick={(e) => e.target === dialog.current && onClose()}>
      <form className="nc-drawer-in" onSubmit={send} noValidate>
        <div className="nc-drawer-head">
          <h2 id="nc-order">Your order</h2>
          <button type="button" aria-label="Close" onClick={onClose}><Icon name="x" /></button>
        </div>

        <div className="nc-drawer-body">
          {sent.length > 0 && (
            <Banner tone="success" title={`${sent.length} ${sent.length === 1 ? 'request' : 'requests'} sent`}>
              The sellers will answer under Enquiries. Pay when you get there.
            </Banner>
          )}
          {!lines.length && !sent.length && <p className="nc-muted">Nothing here yet. Tap + on a snack to add it.</p>}
          <ul>
            {lines.map((line) => (
              <li key={line.id}>
                <div>
                  <b>{line.title}</b>
                  <span>{[line.owner_name, line.location].filter(Boolean).join(' · ')}</span>
                  {problems[line.id] && <span role="alert" className="nc-problem">{problems[line.id]}</span>}
                </div>
                <strong>{line.price > 0 ? formatRupees(line.price) : 'Free'}</strong>
                <button type="button" aria-label={`Remove ${line.title}`} onClick={() => removeFromCart(line.id)} disabled={busy}><Icon name="x" size={16} /></button>
              </li>
            ))}
          </ul>
        </div>

        {lines.length > 0 && (
          <div className="nc-drawer-foot">
            <p><span>Pay when you get there</span><strong>{formatRupees(total)}</strong></p>
            {!token ? (
              <Button to="/login?next=%2Fnight" size="lg" fullWidth>Log in to send</Button>
            ) : user && user.email_verified === false ? (
              <VerifyEmail reason="Confirm your email address before you send a request." />
            ) : (
              <>
                {needsPhone && <PhoneField value={phone} onChange={(e) => setPhone(e.target.value)} error={phoneError} label="Your phone number" />}
                <Button type="submit" size="lg" fullWidth loading={busy}>{busy ? 'Sending…' : 'Send requests to sellers'}</Button>
                <small>Each seller gets their own request. Your phone and email are shared only if they accept.</small>
              </>
            )}
          </div>
        )}
      </form>
    </dialog>
  );
}
