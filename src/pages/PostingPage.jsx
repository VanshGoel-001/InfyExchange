import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Field, FormError, PhoneField } from '../components/Ui';
import VerifyEmail from '../components/VerifyEmail';
import CategoryPicker from '../components/CategoryPicker';
import { InlineError } from '../components/Section';
import Logo from '../components/shell/Logo';
import { Badge, Button, Icon, ListingCard } from '../components/ui/index.js';
import { useAuth } from '../context/AuthContext';
import { useForm } from '../hooks/useForm';
import { useLoad } from '../hooks/useLoad';
import { api } from '../services/api';
import { categoryLabel } from '../utils/categories';
import { CANNOT_LIST, CONDITIONS, RENT_UNITS, formatRupees, labelOf } from '../utils/labels';
import { TYPE_TONE } from '../utils/listingView';
import { IMAGE_TYPES, LIMITS, normalizePhone, phoneProblem, readImageWidth, validateListing, validateNeed } from '../utils/validate';

const LISTING_FIELDS = ['phone', 'brand', 'title', 'category', 'listing_type', 'price', 'price_unit', 'condition', 'pickup_area_id', 'block_no', 'description', 'images'];
const NEED_FIELDS = ['phone', 'title', 'category', 'need_type', 'budget', 'duration', 'location', 'description'];

const STEPS = [
  { title: 'Photos and type', fields: ['images', 'listing_type'] },
  { title: 'Details', fields: ['title', 'brand', 'category', 'condition', 'price', 'price_unit', 'description'] },
  { title: 'Pickup and review', fields: ['pickup_area_id', 'block_no', 'phone'] },
];

const TYPES = [
  { value: 'SELL', title: 'Sell', text: 'Name a price', icon: 'tag' },
  { value: 'RENT', title: 'Rent out', text: 'Per day, week or month', icon: 'repeat' },
  { value: 'LEND', title: 'Lend', text: 'Free, they return it', icon: 'hand' },
  { value: 'GIVEAWAY', title: 'Give away', text: 'Free, keep it', icon: 'gift' },
];

const KINDS = [
  { value: 'BUY', label: 'Buy', icon: 'tag', badge: { tone: 'sale', text: 'Want to buy' } },
  { value: 'RENT', label: 'Rent', icon: 'repeat', badge: { tone: 'rent', text: 'Want to rent' } },
  { value: 'BORROW', label: 'Borrow', icon: 'hand', badge: { tone: 'lend', text: 'Want to borrow' } },
];

// A radio group drawn as chips: the choice is always visible and one tap changes it.
function Choices({ legend, name, options, value, onChange, error }) {
  const id = useId();
  return (
    <div className="po-group" role="radiogroup" aria-labelledby={id}>
      <span className="field-label" id={id}>{legend}</span>
      <div className="po-chips">
        {options.map((option) => (
          <label key={option.value} className="po-chip">
            <input type="radio" name={name} value={option.value} checked={value === option.value} onChange={() => onChange(option.value)} />
            {option.icon && <Icon name={option.icon} size={16} />}
            {option.label}
          </label>
        ))}
      </div>
      {error && <small className="field-error" role="alert">{error}</small>}
    </div>
  );
}

function Frame({ title, children }) {
  return (
    <div className="po">
      <div className="po-bar" role="banner">
        <Logo />
        <span className="po-bar-title">{title}</span>
        <Link to="/" className="po-cancel"><span>Cancel</span><Icon name="x" /></Link>
      </div>
      {children}
    </div>
  );
}

// Sends the post, warning before the tab is closed only while it is on its way.
function usePosting(initial, validate, fields) {
  const abortRef = useRef(null);
  const form = useForm(initial, validate, fields, { context: 'post' });
  useEffect(() => () => abortRef.current?.abort(), []);
  useEffect(() => {
    if (!form.busy) return undefined;
    const warn = (event) => {
      event.preventDefault();
      event.returnValue = '';
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [form.busy]);
  const signal = () => {
    abortRef.current = new AbortController();
    return abortRef.current.signal;
  };
  return { form, signal };
}

function PostListing() {
  const navigate = useNavigate();
  const { token, user, refreshUser } = useAuth();
  // Asked for once, with the first post; after that the saved number is used.
  const needsPhone = !user.phone;
  const [step, setStep] = useState(0);
  const [photoProblem, setPhotoProblem] = useState('');
  const formRef = useRef(null);
  const submitted = useRef(false);

  const { form, signal } = usePosting(
    { title: '', brand: '', phone: '', category: '', listing_type: 'SELL', price: '', price_unit: 'day', condition: '', pickup_area_id: '', block_no: '', description: '', images: [] },
    // Extra rules that depend on the whole form, on top of the shared length/number checks.
    (v) => ({
      ...validateListing(v),
      ...(v.category ? {} : { category: 'Choose a category.' }),
      ...(needsPhone && phoneProblem(v.phone) ? { phone: phoneProblem(v.phone) } : {}),
      ...(v.condition ? {} : { condition: 'Choose the item’s condition.' }),
    }),
    LISTING_FIELDS
  );
  const { values, bind, set, error } = form;
  const isPaid = ['SELL', 'RENT'].includes(values.listing_type);
  const isRent = values.listing_type === 'RENT';

  // The pickup areas are real data from the server, or an honest "couldn't load"; never a made-up list.
  const areaLoad = useLoad(() => api.pickupAreas(), []);
  const areas = areaLoad.data;
  const area = areas?.find((a) => String(a.id) === String(values.pickup_area_id));

  const previews = useMemo(() => values.images.map((file) => URL.createObjectURL(file)), [values.images]);
  useEffect(() => () => previews.forEach((url) => URL.revokeObjectURL(url)), [previews]);

  // A problem the server reports on an earlier step takes the person back to it.
  useEffect(() => {
    if (!submitted.current || form.busy) return;
    const bad = STEPS.findIndex((s) => s.fields.some((field) => error(field)));
    submitted.current = false;
    if (bad >= 0) setStep(bad);
  });

  const addPhotos = async (event) => {
    const picked = Array.from(event.target.files || []);
    event.target.value = ''; // lets the same file be picked again after removing it
    if (!picked.length) return;
    const accepted = [];
    const tooSmall = [];
    for (const file of picked) {
      // Wrong type or size is explained by the form check; only a readable, narrow photo is turned away here.
      const width = IMAGE_TYPES.includes(file.type) && file.size <= LIMITS.imageBytes ? await readImageWidth(file) : null;
      if (width !== null && width < LIMITS.imageMinWidth) tooSmall.push(`"${file.name}" is only ${width} px wide. Use a photo at least ${LIMITS.imageMinWidth} px wide.`);
      else accepted.push(file);
    }
    setPhotoProblem(tooSmall.join(' '));
    if (accepted.length) set('images', [...values.images, ...accepted]);
  };

  const send = form.handleSubmit(async (v) => {
    const data = new FormData();
    data.append('title', v.title.trim());
    data.append('category', v.category);
    data.append('listing_type', v.listing_type);
    data.append('price', String(isPaid ? Number(v.price) : 0));
    if (isRent) data.append('price_unit', v.price_unit);
    data.append('condition', v.condition);
    data.append('pickup_area_id', v.pickup_area_id);
    if (v.block_no.trim()) data.append('block_no', v.block_no.trim());
    data.append('description', v.description.trim());
    if (v.brand.trim()) data.append('brand', v.brand.trim());
    if (needsPhone) data.append('phone', normalizePhone(v.phone));
    v.images.forEach((file) => data.append('images', file));
    const created = await api.createListing(data, token, signal(), form.idempotencyKey());
    if (needsPhone) await refreshUser().catch(() => {});
    // replace: the finished form leaves history, so Back (browser or phone) returns to the page before posting.
    navigate(`/listings/${created.id}`, { replace: true, state: { notice: 'Your listing is live. Other trainees can now find it.' } });
  });

  // "Continue" checks only what is on this step.
  const next = () => {
    const fields = STEPS[step].fields;
    fields.forEach((field) => bind(field).onBlur());
    const problems = { ...validateListing(values), ...(values.category ? {} : { category: 'Choose a category.' }), ...(values.condition ? {} : { condition: 'x' }) };
    const first = fields.find((field) => problems[field]);
    if (first) {
      const element = formRef.current?.elements[first];
      (element && !element.focus ? element[0] : element)?.focus();
      return;
    }
    setStep((current) => current + 1);
    window.scrollTo(0, 0);
  };

  const onSubmit = (event) => {
    if (step < STEPS.length - 1) {
      event.preventDefault();
      next();
      return;
    }
    submitted.current = true;
    send(event);
  };

  if (user.email_verified === false) {
    return (
      <Frame title="Post a listing">
        <main className="po-gate"><VerifyEmail reason="Confirm your email address before you post a listing." /></main>
      </Frame>
    );
  }

  const where = area ? (values.block_no ? `${area.name} - ${values.block_no}` : area.name) : 'Pickup area';

  return (
    <Frame title="Post a listing">
      <div className="po-progress" aria-hidden="true"><span style={{ width: `${((step + 1) / STEPS.length) * 100}%` }} /></div>
      <main className="po-main">
        <div className="po-head">
          <h1>Post a listing</h1>
          <ol className="po-steps">
            {STEPS.map((s, i) => (
              <li key={s.title} aria-current={i === step ? 'step' : undefined}>
                <button type="button" disabled={i > step} onClick={() => setStep(i)}><span>{i + 1}</span>{s.title}</button>
              </li>
            ))}
          </ol>
          <span className="po-step-count">Step {step + 1} of {STEPS.length}</span>
        </div>

        <form ref={formRef} className="po-form" onSubmit={onSubmit} noValidate>
          <section hidden={step !== 0}>
            <div className="po-group">
              <span className="field-label">Photos</span>
              <small className="field-hint">Up to {LIMITS.images}. JPEG, PNG or WebP, 5 MB each, at least {LIMITS.imageMinWidth} px wide. The first one is the cover.</small>
              <div className="po-photos">
                {previews.map((url, index) => (
                  <figure key={url}>
                    <img src={url} alt={values.images[index].name} />
                    {index === 0 && <figcaption>Cover</figcaption>}
                    <button type="button" aria-label={`Remove ${values.images[index].name}`} onClick={() => { setPhotoProblem(''); set('images', values.images.filter((_, i) => i !== index)); }}><Icon name="x" size={16} /></button>
                  </figure>
                ))}
                {values.images.length < LIMITS.images && (
                  <>
                    <label className="po-add po-camera">
                      <Icon name="camera" />Camera
                      <input type="file" accept={IMAGE_TYPES.join(',')} capture="environment" onChange={addPhotos} />
                    </label>
                    <label className="po-add">
                      <Icon name="image" />Add
                      <input type="file" name="images" multiple accept={IMAGE_TYPES.join(',')} onChange={addPhotos} />
                    </label>
                  </>
                )}
              </div>
              {(error('images') || photoProblem) && <small className="field-error" role="alert">{error('images') || photoProblem}</small>}
            </div>

            <div className="po-group" role="radiogroup" aria-labelledby="po-type">
              <h2 id="po-type">What do you want to do with it?</h2>
              <div className="po-types">
                {TYPES.map((type) => (
                  <label key={type.value} className="po-type">
                    <input type="radio" name="listing_type" value={type.value} checked={values.listing_type === type.value} onChange={() => set('listing_type', type.value)} />
                    <span className={`po-type-icon is-${TYPE_TONE[type.value]}`}><Icon name={type.icon} /></span>
                    <span><b>{type.title}</b><small>{type.text}</small></span>
                  </label>
                ))}
              </div>
            </div>
          </section>

          <section hidden={step !== 1}>
            <p className="po-rules" role="note">{CANNOT_LIST}</p>
            <Field label="Item name" required error={error('title')}>
              <input {...bind('title')} maxLength={LIMITS.title[1]} placeholder="e.g. Yonex badminton racket" />
            </Field>
            <Field label="Brand, optional" error={error('brand')}>
              <input {...bind('brand')} maxLength={LIMITS.brand[1]} placeholder="e.g. Yonex" />
            </Field>
            <CategoryPicker value={values.category} onChange={(slug) => set('category', slug)} kind="LISTING" title={values.title} error={error('category')} />
            <Choices legend="Condition" name="condition" options={CONDITIONS} value={values.condition} onChange={(value) => set('condition', value)} error={error('condition')} />
            {isPaid ? (
              <>
                <Field label="Price (₹)" required error={error('price')} hint="Whole rupees, for example 500.">
                  <input {...bind('price')} type="text" inputMode="numeric" placeholder="e.g. 500" />
                </Field>
                {isRent && <Choices legend="Charged" name="price_unit" options={RENT_UNITS} value={values.price_unit} onChange={(value) => set('price_unit', value)} error={error('price_unit')} />}
              </>
            ) : (
              <p className="po-muted">No price needed: this one is free.</p>
            )}
            <Field label="Description" required error={error('description')} hint={`${values.description.trim().length} / ${LIMITS.description[1]}`}>
              <textarea {...bind('description')} maxLength={LIMITS.description[1]} placeholder="Describe the item: brand, age, any scratches or missing parts." />
            </Field>
          </section>

          <section hidden={step !== 2}>
            <Choices
              legend="Pickup area"
              name="pickup_area_id"
              options={(areas ?? []).map((a) => ({ value: String(a.id), label: a.name }))}
              value={String(values.pickup_area_id)}
              onChange={(value) => { set('pickup_area_id', value); set('block_no', ''); }}
              error={error('pickup_area_id')}
            />
            {areaLoad.status === 'failed' && !areas && <InlineError error={areaLoad.error} onRetry={areaLoad.reload} />}
            {area?.has_blocks && (
              <Field label="Block no., optional" error={error('block_no')}>
                <input {...bind('block_no')} onChange={(event) => set('block_no', event.target.value.replace(/[^0-9]/g, '').slice(0, 3))} inputMode="numeric" placeholder="1 to 100" />
              </Field>
            )}
            {needsPhone && <PhoneField {...bind('phone')} error={error('phone')} label="Your phone number" />}
            <dl className="po-review">
              <div><dt>Item</dt><dd>{values.title || '—'}</dd></div>
              <div><dt>Category</dt><dd>{values.category ? categoryLabel(values.category) : '—'}</dd></div>
              <div><dt>Condition</dt><dd>{labelOf(CONDITIONS, values.condition) || '—'}</dd></div>
              <div><dt>Price</dt><dd>{isPaid ? `${formatRupees(Number(values.price) || 0)}${isRent ? ` / ${values.price_unit}` : ''}` : 'Free'}</dd></div>
              <div><dt>Photos</dt><dd>{values.images.length}</dd></div>
            </dl>
            <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
          </section>

          <div className="po-actions">
            {step > 0 && <Button variant="tertiary" onClick={() => setStep(step - 1)} disabled={form.busy}>Back</Button>}
            <Button type="submit" size="lg" loading={form.busy}>{step < STEPS.length - 1 ? 'Continue' : form.busy ? 'Posting…' : 'Post listing'}</Button>
          </div>
        </form>

        <aside className="po-preview" aria-label="Preview">
          <span>PREVIEW</span>
          <ListingCard
            type={TYPE_TONE[values.listing_type]}
            title={values.title || 'Your item'}
            price={Number(values.price) || 0}
            unit={isRent ? values.price_unit : undefined}
            image={previews[0]}
            imageLabel={values.category ? categoryLabel(values.category) : 'Photo'}
            note={labelOf(CONDITIONS, values.condition) || undefined}
            location={where}
            posted="Just now"
          />
          <small>This is how trainees will see it in Browse.</small>
        </aside>
      </main>
    </Frame>
  );
}

function PostRequest() {
  const navigate = useNavigate();
  const { token, user, refreshUser } = useAuth();
  const [params] = useSearchParams();
  const needsPhone = !user.phone;
  // "Post a request" from an empty search arrives with what was searched for.
  const prefill = (params.get('title') || '').slice(0, LIMITS.title[1]);

  const { form, signal } = usePosting(
    { title: prefill, phone: '', category: '', need_type: 'BUY', budget: '', duration: '', location: '', description: '' },
    (v) => ({
      ...validateNeed(v),
      ...(v.category ? {} : { category: 'Choose a category.' }),
      ...(needsPhone && phoneProblem(v.phone) ? { phone: phoneProblem(v.phone) } : {}),
    }),
    NEED_FIELDS
  );
  const { values, bind, set, error } = form;
  const needsDuration = values.need_type !== 'BUY';
  const kind = KINDS.find((k) => k.value === values.need_type);

  const send = form.handleSubmit(async (v) => {
    await api.createNeed(
      {
        title: v.title.trim(),
        category: v.category,
        need_type: v.need_type,
        duration: needsDuration ? v.duration.trim() || null : null,
        budget: Number(v.budget || 0),
        location: v.location.trim(),
        description: v.description.trim(),
        ...(needsPhone ? { phone: normalizePhone(v.phone) } : {}),
      },
      token,
      signal(),
      form.idempotencyKey()
    );
    // Before leaving the page: a page change cancels reads that are still waiting.
    if (needsPhone) await refreshUser().catch(() => {});
    navigate('/me/requests', { replace: true, state: { notice: 'Your request is posted. Other trainees can now see it.' } });
  });

  if (user.email_verified === false) {
    return (
      <Frame title="Ask for something">
        <main className="po-gate"><VerifyEmail reason="Confirm your email address before you post a request." /></main>
      </Frame>
    );
  }

  return (
    <Frame title="Ask for something">
      <main className="po-main">
        <div className="po-head">
          <div>
            <h1>Ask for something</h1>
            <p>Trainees who have it can offer one of their listings. You choose who to go ahead with.</p>
          </div>
        </div>

        <form className="po-form" onSubmit={send} noValidate>
          <section>
            <Choices legend="You want to" name="need_type" options={KINDS} value={values.need_type} onChange={(value) => set('need_type', value)} />
            <Field label="What do you need?" required error={error('title')} hint={prefill ? 'Prefilled from your search.' : undefined}>
              <input {...bind('title')} maxLength={LIMITS.title[1]} placeholder="e.g. Badminton racket for a week" />
            </Field>
            <CategoryPicker value={values.category} onChange={(slug) => set('category', slug)} kind="NEED" title={values.title} error={error('category')} />
            <div className="po-two">
              <Field label="Budget (₹), optional" error={error('budget')} hint="The most you can pay. Leave empty if open.">
                <input {...bind('budget')} type="text" inputMode="numeric" placeholder="e.g. 300" />
              </Field>
              {needsDuration && (
                <Field label="For how long?" error={error('duration')} hint="Optional.">
                  <input {...bind('duration')} maxLength={LIMITS.duration[1]} placeholder="e.g. 2 weeks" />
                </Field>
              )}
            </div>
            <Field label="Where are you?" required error={error('location')}>
              <input {...bind('location')} maxLength={LIMITS.location[1]} placeholder="e.g. ECC 12, Food Court 2" />
            </Field>
            <Field label="Details" required error={error('description')} hint={`${values.description.trim().length} / ${LIMITS.description[1]}`}>
              <textarea {...bind('description')} maxLength={LIMITS.description[1]} placeholder="Describe what you need: brand, size, how you will use it." />
            </Field>
            <p className="po-rules" role="note">{CANNOT_LIST}</p>
            {needsPhone && <PhoneField {...bind('phone')} error={error('phone')} label="Your phone number" />}
            <FormError failure={form.failure} onRetry={form.resubmit}>{form.formError}</FormError>
          </section>
          <div className="po-actions">
            <Button type="submit" size="lg" loading={form.busy}>{form.busy ? 'Posting…' : 'Post request'}</Button>
          </div>
        </form>

        <aside className="po-preview" aria-label="Preview">
          <span>PREVIEW</span>
          <div className="rq-card">
            <div className="rq-top"><Badge tone={kind.badge.tone} icon={kind.icon}>{kind.badge.text}</Badge><span>Just now</span></div>
            <h3>{values.title || 'What you need'}</h3>
            <div className="rq-facts">
              {Number(values.budget) > 0 && <span>Up to {formatRupees(Number(values.budget))}</span>}
              {needsDuration && values.duration && <span>For {values.duration}</span>}
              {values.location && <span>{values.location}</span>}
            </div>
            <div className="rq-foot"><span className="cm-btn cm-btn-secondary" aria-hidden="true"><Icon name="hand" />I have this</span></div>
          </div>
        </aside>
      </main>
    </Frame>
  );
}

export default function PostingPage({ need = false }) {
  return need ? <PostRequest /> : <PostListing />;
}
