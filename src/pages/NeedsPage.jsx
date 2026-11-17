import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Header } from '../components/Layout';
import { Banner } from '../components/Ui';
import { NeedCard } from '../components/Cards';
import OfferSheet from '../components/OfferSheet';
import { InlineError, SectionBoundary } from '../components/Section';
import { SkeletonCard } from '../components/ErrorBoundary';
import { useAuth } from '../context/AuthContext';
import { api, safe } from '../services/api';
import { applyClientFilters } from '../utils/filters';
import CategoryChips, { Chip } from '../components/CategoryChips';
import { NEED_TYPES } from '../utils/labels';

const emptyFilters = { search: '', category: '', need_type: '', location: '' };

export default function NeedsPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { token, user, loading: authLoading } = useAuth();
  const mine = params.get('scope') === 'mine';
  // null until the first real answer: an empty list is a real answer, a failed request is not.
  const [items, setItems] = useState(null);
  const [filters, setFilters] = useState(emptyFilters);
  const [loading, setLoading] = useState(true);
  const [failure, setFailure] = useState(null);
  const [applied, setApplied] = useState(false);
  const [offering, setOffering] = useState(null);
  const [offerNotice, setOfferNotice] = useState('');

  // Only the newest request may update the screen: a slow answer to an earlier search must not overwrite it.
  const latest = useRef(0);

  const load = async (nextFilters = filters) => {
    const ticket = ++latest.current;
    setLoading(true);
    const query = Object.fromEntries(Object.entries(nextFilters).filter(([, value]) => value));
    const result = await safe(mine ? api.myNeeds(token) : api.needs({ limit: 100, ...query }));
    if (ticket !== latest.current || result.aborted) return;
    setLoading(false);
    if (!result.ok) {
      // Keep whatever was on screen and say so in one line; never turn a failure into "no needs".
      setFailure(result.error);
      return;
    }
    setFailure(null);
    setItems(mine && Object.keys(query).length ? applyClientFilters(result.data, query) : result.data);
    setApplied(Object.keys(query).length > 0);
  };

  useEffect(() => {
    if (mine && !authLoading && !user) {
      navigate('/login', { replace: true });
      return;
    }
    if (mine && authLoading) return;
    load(emptyFilters);
  }, [mine, token, user, authLoading]);

  // Choosing a chip searches at once; typing searches after a short pause. Nothing to press.
  const choose = (changes) => {
    const next = { ...filters, ...changes };
    setFilters(next);
    load(next);
  };
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return undefined;
    }
    const timer = setTimeout(() => load(filters), 450);
    return () => clearTimeout(timer);
  }, [filters.search, filters.location]);
  const typed = (key, value) => setFilters((current) => ({ ...current, [key]: value }));
  const clear = () => {
    setFilters(emptyFilters);
    load(emptyFilters);
  };

  return (
    <>
      <Header />
      <main className="wide catalogue-page">
        <Banner
          title={mine ? 'My needs' : 'Community needs'}
          subtitle={
            mine
              ? 'Things you have asked the community for.'
              : 'See what other trainees are looking for. Have one to spare? Post it as an item.'
          }
          kind="need"
          action={mine ? 'See all needs' : 'Post a need'}
          to={mine ? '/needs' : '/needs/new'}
        />

        <section className="filter-bar need-filter-bar" aria-label="Search and filters">
          <input
            className="filter-text"
            aria-label="Search needs"
            value={filters.search}
            onChange={(event) => typed('search', event.target.value)}
            placeholder="Search title, description or place"
          />
          <CategoryChips value={filters.category} onChange={(slug) => choose({ category: slug })} kind="NEED" />
          <div className="chip-row quick" aria-label="More filters">
            <span className="chip-label">Looking to</span>
            {NEED_TYPES.map((type) => (
              <Chip key={type.value} selected={filters.need_type === type.value} onClick={() => choose({ need_type: filters.need_type === type.value ? '' : type.value })}>{type.label}</Chip>
            ))}
            <input
              className="chip-input wide"
              aria-label="Location"
              value={filters.location}
              onChange={(event) => typed('location', event.target.value)}
              placeholder="Pickup place, e.g. ECC"
            />
            {(filters.search || filters.category || filters.need_type || filters.location) && <button type="button" className="filter-clear" onClick={clear}>Clear all</button>}
          </div>
        </section>

        {offerNotice && <p role="status" className="flash">{offerNotice}</p>}

        {mine && (
          <p className="scope-note">
            Showing only your needs. <Link to="/needs">See everyone’s needs</Link>
          </p>
        )}

        <div className="needs-body">
          <section>
            <h2>
              {items === null ? (loading ? 'Loading…' : 'Needs') : `${items.length} ${items.length === 1 ? 'need' : 'needs'}${applied ? ' match your filters' : ''}`}
            </h2>

            <SectionBoundary name="needs list" context="needs">
              {failure && <InlineError error={failure} context={filters.search ? 'search' : 'needs'} onRetry={() => load(filters)} />}

              {items === null && loading && (
                <div className="grid needs-grid">
                  {[...Array(6)].map((_, i) => (
                    <SkeletonCard key={i} />
                  ))}
                </div>
              )}

              {items !== null && (
                <div className="grid needs-grid">
                  {items.map((item, index) => (
                    <NeedCard
                      item={item}
                      i={index}
                      key={item.id}
                      footer={
                        user?.id === item.user_id ? null : user ? (
                          <button type="button" className="outline" onClick={() => { setOfferNotice(''); setOffering(item); }}>I have this</button>
                        ) : (
                          <Link className="outline" to={`/login?next=${encodeURIComponent('/needs')}`}>Log in to offer</Link>
                        )
                      }
                    />
                  ))}
                </div>
              )}
            </SectionBoundary>

            {items !== null && !loading && !items.length && !failure && (
              <div className="empty-block">
                {applied ? (
                  <>
                    <p>Nothing matches those filters.</p>
                    <button type="button" className="outline" onClick={clear}>Clear filters</button>
                  </>
                ) : (
                  <>
                    <p>{mine ? 'You have not posted any needs yet.' : 'No one has asked for anything yet.'}</p>
                    <Link className="primary" to="/needs/new">Post a need</Link>
                  </>
                )}
              </div>
            )}
          </section>

          <aside className="help-aside">
            <div className="tips">
              <h3>How needs work</h3>
              <p>A request tells everyone what you are looking for.</p>
              <p>Trainees who have it can post it as a listing, and you will find it under Browse listings.</p>
              <p>
                Got something someone asked for? <Link to="/listings/new">Post it as a listing</Link>.
              </p>
            </div>
          </aside>
        </div>
      </main>
      {offering && (
        <OfferSheet
          need={offering}
          onClose={() => setOffering(null)}
          onDone={() => {
            setOfferNotice(`Your offer for “${offering.title}” was sent. You will be told when they answer.`);
            setOffering(null);
          }}
        />
      )}
    </>
  );
}
