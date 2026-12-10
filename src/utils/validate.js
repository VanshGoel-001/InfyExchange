import { formatRupees, looksLikeLink } from './labels';

// Client-side checks. They mirror the backend's limits exactly (backend/app/schemas, routers/listings.py)
// so people hear about a mistake next to the field instead of from a failed request.
// The server stays authoritative: change a limit here and there together.

export const LIMITS = {
  name: [2, 100],
  // People may type spaces, hyphens or a +91 prefix; normalizePhone() reduces that to the bare number.
  phoneInput: 25,
  password: [8, 100],
  title: [2, 150],
  brand: [0, 60],
  location: [2, 100],
  description: [2, 2000],
  duration: [0, 100],
  message: [0, 500],
  chatMessage: 1000,
  report: [5, 500],
  images: 5,
  imageBytes: 5 * 1024 * 1024,
  // Narrower photos look blurry in the 4:3 frame; the server rejects them too.
  imageMinWidth: 600,
  block: [1, 100],
  // The database stores whole rupees in a 32-bit column; this keeps typos from turning into a server error.
  maxAmount: 10_000_000,
};

export const IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp'];

// An id from a URL that can exist: 1..2147483647 in plain digits (backend/app/utils/ids.py). Anything else is "not found".
export const isRecordId = (value) => /^[1-9][0-9]{0,9}$/.test(String(value ?? '')) && Number(value) <= 2_147_483_647;

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// Letters (any script), spaces and . ' ’ - only, and nothing that looks like a link. Mirrors backend/app/utils/names.py.
const personName = (value) => {
  const text = String(value ?? '').trim();
  if (!text) return '';
  // ZWJ/ZWNJ shape Indic conjuncts (e.g. ksha, written with a ZWJ): allowed only between two letters or marks, as on the server.
  const joined = text.replace(/(?<=[\p{L}\p{M}])[\u200c\u200d](?=[\p{L}\p{M}])/gu, '');
  return /^[\p{L}\p{M} .'’-]+$/u.test(joined) && !looksLikeLink(text) ? '' : "Use only letters, spaces and . ' - in your name.";
};

// Spaces and invisible format characters (zero-width space, ZWJ/ZWNJ, BOM...) are not typed text: the ends are
// cleaned and format characters never count towards a minimum. Mirrors backend/app/utils/text.py.
export const cleanText = (value) => String(value ?? '').replace(/^[\s\p{Cf}]+|[\s\p{Cf}]+$/gu, '');

const length = (value, label, [min, max]) => {
  const size = cleanText(value).length;
  const visible = cleanText(value).replace(/\p{Cf}/gu, '').length;
  if (visible === 0 && min > 0) return `Enter ${label}.`;
  if (visible < min) return `${label[0].toUpperCase()}${label.slice(1)} needs at least ${min} characters.`;
  if (size > max) return `${label[0].toUpperCase()}${label.slice(1)} can be at most ${max} characters (now ${size}).`;
  return '';
};

// Whole rupees only: the API rejects decimals.
const amount = (value, label, { required }) => {
  const text = String(value ?? '').trim();
  if (!text) return required ? `Enter ${label}.` : '';
  if (!/^\d+$/.test(text)) return `${label[0].toUpperCase()}${label.slice(1)} must be a whole number of rupees, like 500.`;
  const number = Number(text);
  if (required && number <= 0) return `${label[0].toUpperCase()}${label.slice(1)} must be more than ₹0.`;
  if (number > LIMITS.maxAmount) return `${label[0].toUpperCase()}${label.slice(1)} can be at most ${formatRupees(LIMITS.maxAmount)}.`;
  return '';
};

export const todayISO = () => {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
};

const email = (value) => {
  const text = String(value ?? '').trim();
  if (!text) return 'Enter your email address.';
  return EMAIL.test(text) ? '' : 'Enter a valid email address, like name@gmail.com.';
};

const password = (value) => {
  if (!value) return 'Create a password.';
  const [min, max] = LIMITS.password;
  if (value.length < min) return `Use at least ${min} characters.`;
  if (value.length > max) return `Use at most ${max} characters.`;
  if (!/[A-Za-z]/.test(value) || !/\d/.test(value)) return 'Include at least one letter and one number.';
  return '';
};

// Same rule as the server (backend/app/utils/phone.py): strip spaces, hyphens and a leading +91.
// Only the ASCII space and hyphen: a tab, no-break space or look-alike hyphen is refused, not removed.
export const normalizePhone = (value) => {
  const text = String(value ?? '').replace(/[ -]/g, '');
  return text.startsWith('+91') ? text.slice(3) : text;
};

const phone = (value) => {
  if (!String(value ?? '').trim()) return 'Enter your phone number.';
  return /^[6-9][0-9]{9}$/.test(normalizePhone(value)) ? '' : 'Enter a valid 10-digit mobile number.';
};

// A real calendar day: 2023-02-29 does not survive a round trip through Date, and the server refuses it too.
const realDate = (text) => /^\d{4}-\d{2}-\d{2}$/.test(text) && !Number.isNaN(Date.parse(`${text}T00:00:00Z`)) && new Date(`${text}T00:00:00Z`).toISOString().slice(0, 10) === text;

const joiningDate = (value) => {
  if (!value) return 'Pick the date you joined Infosys.';
  if (!realDate(value)) return 'Pick a real date.';
  return value > todayISO() ? 'The joining date cannot be in the future.' : '';
};

const compact = (errors) => Object.fromEntries(Object.entries(errors).filter(([, message]) => message));

export const validateLogin = (v) =>
  compact({
    email: email(v.email),
    password: v.password ? '' : 'Enter your password.',
  });

export const validateRegister = (v) =>
  compact({
    name: length(v.name, 'your name', LIMITS.name) || personName(v.name),
    email: email(v.email),
    password: password(v.password),
    confirm: !v.confirm ? 'Type the password again.' : v.confirm !== v.password ? 'The two passwords do not match.' : '',
    role: v.role ? '' : 'Choose your role.',
    joining_date: joiningDate(v.joining_date),
  });

export const validateProfileDetails = (v) =>
  compact({
    phone: phone(v.phone),
    role: v.role ? '' : 'Choose your role.',
    joining_date: joiningDate(v.joining_date),
  });

// The phone is asked for with the first post or enquiry (and can be changed from the profile), not at sign-up.
export const phoneProblem = phone;
export const validatePhoneOnly = (v) => compact({ phone: phone(v.phone) });

const sixDigits = (value) => (/^[0-9]{6}$/.test(String(value ?? '').trim()) ? '' : 'Enter the 6-digit code from the email.');
const repeated = (first, second) => (!second ? 'Type the password again.' : second !== first ? 'The two passwords do not match.' : '');

export const validateForgot = (v) => compact({ email: email(v.email) });

export const validateReset = (v) =>
  compact({
    code: sixDigits(v.code),
    new_password: password(v.new_password),
    confirm: repeated(v.new_password, v.confirm),
  });

export const validateNewPassword = (v, needsCurrent) =>
  compact({
    current_password: needsCurrent && !v.current_password ? 'Enter your current password.' : '',
    new_password: password(v.new_password),
    confirm: repeated(v.new_password, v.confirm),
  });

export const validateProfileEdit = (v) =>
  compact({
    role: v.role ? '' : 'Choose your role.',
    joining_date: joiningDate(v.joining_date),
  });

const imageErrors = (files) => {
  if (files.length > LIMITS.images) return `You can add up to ${LIMITS.images} photos.`;
  for (const file of files) {
    if (!IMAGE_TYPES.includes(file.type)) return `"${file.name}" is not a JPEG, PNG or WebP picture.`;
    if (file.size > LIMITS.imageBytes) return `"${file.name}" is larger than 5 MB.`;
  }
  return '';
};

// Block numbers are optional, digits only, 1-100.
const blockNo = (value) => {
  const text = String(value ?? '').trim();
  if (!text) return '';
  const number = Number(text);
  return /^\d+$/.test(text) && number >= LIMITS.block[0] && number <= LIMITS.block[1]
    ? ''
    : `Block number must be between ${LIMITS.block[0]} and ${LIMITS.block[1]}.`;
};

// Pixel width of a picked photo, or null when the browser cannot read it (the server then decides).
export async function readImageWidth(file) {
  try {
    const bitmap = await createImageBitmap(file);
    const { width } = bitmap;
    bitmap.close?.();
    return width;
  } catch {
    return null;
  }
}

export const validateListing = (v) =>
  compact({
    title: length(v.title, 'a name for the item', LIMITS.title),
    brand: length(v.brand, 'the brand', LIMITS.brand),
    price: v.listing_type === 'SELL' || v.listing_type === 'RENT' ? amount(v.price, 'the price', { required: true }) : '',
    pickup_area_id: v.pickup_area_id ? '' : 'Choose a pickup area.',
    block_no: blockNo(v.block_no),
    description: length(v.description, 'a description', LIMITS.description),
    images: imageErrors(v.images),
  });

export const validateNeed = (v) =>
  compact({
    title: length(v.title, 'what you need', LIMITS.title),
    budget: amount(v.budget, 'the budget', { required: false }),
    duration: length(v.duration, 'the duration', LIMITS.duration),
    location: length(v.location, 'a location', LIMITS.location),
    description: length(v.description, 'a description', LIMITS.description),
  });

export const validateInterest = (v) => compact({ message: length(v.message, 'the message', LIMITS.message) });

export const validatePriceEdit = (v) => compact({ price: amount(v.price, 'the price', { required: true }) });

export const validateReport = (v) => compact({ reason: length(v.reason, 'what went wrong', LIMITS.report) });

// Turn a failed request into per-field messages plus one general message.
// The backend reports validation problems as "field: message" strings (see api.js).
export function splitServerError(error, knownFields) {
  const fields = {};
  const general = [];

  for (const [field, message] of Object.entries(error?.fields ?? {})) {
    if (knownFields.includes(field)) fields[field] = message;
    else general.push(message);
  }

  if (!Object.keys(fields).length && !general.length) {
    const message = error?.message || 'Something went wrong. Please try again.';
    // Plain messages such as "Phone number already registered" belong next to their field.
    const guess = knownFields.find((field) => new RegExp(`\\b${field.replace('_', '.?')}\\b`, 'i').test(message));
    const special = /gmail|domain/i.test(message) && knownFields.includes('email') ? 'email' : guess;
    if (special) fields[special] = message;
    else general.push(message);
  }

  return { fields, general: general.join(' ') };
}
