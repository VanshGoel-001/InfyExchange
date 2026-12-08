import { useState } from 'react';
import { api, toFailure } from '../services/api';
import { failureCopy } from '../utils/messages';
import { Button } from './ui/index.js';

/**
 * Reveals the other person's contact details once the enquiry is accepted.
 * Nothing is fetched until the click, so details are not loaded for every row.
 * The server still checks that the request is accepted, that you are one of the two people, and that neither
 * has blocked the other.
 */
export default function ContactReveal({ interestId, token, name, onRevealed }) {
  const [state, setState] = useState('idle'); // idle | loading | revealed | error
  const [contact, setContact] = useState(null);
  const [error, setError] = useState('');

  const reveal = async () => {
    setState('loading');
    setError('');
    try {
      setContact(await api.contact(interestId, token));
      setState('revealed');
      onRevealed?.();
    } catch (e) {
      const failure = failureCopy(toFailure(e), 'generic');
      // A refusal here has a reason worth reading (a block, for example).
      setError(e?.status === 403 ? e.message : failure.text);
      setState('error');
    }
  };

  if (state === 'revealed' && contact) {
    return (
      <div className="cr">
        <b>{contact.name}</b>
        <a href={`mailto:${contact.email}`}>{contact.email}</a>
        <a href={`tel:${contact.phone}`}>{contact.phone}</a>
      </div>
    );
  }

  return (
    <div className="cr-wrap">
      <Button variant="secondary" icon="eye" fullWidth loading={state === 'loading'} onClick={reveal}>
        {name ? `Show ${name.split(' ')[0]}'s contact details` : 'Show contact details'}
      </Button>
      {state === 'error' && <small className="field-error" role="alert">{error}</small>}
    </div>
  );
}
