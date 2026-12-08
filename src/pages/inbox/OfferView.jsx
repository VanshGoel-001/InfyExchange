import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Button, Icon, PriceTag } from '../../components/ui/index.js';
import { useAuth } from '../../context/AuthContext';
import { api, toFailure } from '../../services/api';
import { failureCopy } from '../../utils/messages';

/** An offer on a request that has not become a chat: the requester accepts or declines it. */
export default function OfferView({ row, onDone }) {
  const { token } = useAuth();
  const { offer, incoming } = row;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const answer = async (accept) => {
    setBusy(true);
    setError('');
    try {
      const result = await (accept ? api.acceptOffer(offer.id, token) : api.declineOffer(offer.id, token));
      await onDone(accept ? result.interest_id : null);
    } catch (e) {
      setError(e?.status === 403 ? e.message : failureCopy(toFailure(e), 'generic').text);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <section className="ib-chat" aria-label="Offer">
        <div className="ib-head">
          <Link className="ib-back" to="/inbox" aria-label="Back to Inbox"><Icon name="left" /></Link>
          <div className="ib-who"><b>{row.name}</b><span>{row.line}</span></div>
        </div>
        <div className="ib-messages">
          <div className="ib-bubble">
            <p>{incoming ? 'Offers you' : 'You offered'} <Link to={`/listings/${offer.listing_id}`}>{offer.listing_title}</Link> for “{offer.need_title}”.</p>
            <PriceTag type={offer.listing_price > 0 ? 'sale' : 'free'} amount={offer.listing_price} size="sm" />
            {offer.message && <p>“{offer.message}”</p>}
          </div>
        </div>
        <p className="ib-closed">{offer.status === 'DECLINED' ? 'This offer was declined.' : incoming ? 'Accept the offer to start chatting.' : `Waiting for ${row.name} to answer.`}</p>
      </section>

      <aside className="ib-deal" aria-label="This deal">
        <h2>This deal</h2>
        {error && <p role="alert" className="error">{error}</p>}
        {incoming && offer.status === 'PENDING' ? (
          <>
            <p>Accepting opens a chat, and you can then share contact details.</p>
            <Button icon="check" fullWidth loading={busy} onClick={() => answer(true)}>Accept offer</Button>
            <Button variant="secondary" fullWidth disabled={busy} onClick={() => answer(false)}>Decline</Button>
          </>
        ) : (
          <p>{offer.status === 'DECLINED' ? 'Nothing more to do here.' : 'You will be told when they answer.'}</p>
        )}
        {offer.interest_id && <Button variant="secondary" fullWidth to={`/inbox/${offer.interest_id}`}>Open chat</Button>}
      </aside>
    </>
  );
}
