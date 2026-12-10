// Client form rules (src/utils/validate.js) on the edge inputs the server refuses or accepts.
// The server side is backend/tests/test_api_input_edges.py; the two must agree.
//   node scripts/checks/validate.check.mjs        (exit 1 on any failure)
import { registerHooks } from 'node:module';

// src/ imports leave out ".js" (Vite resolves them); add it so Node can load the same files.
registerHooks({
  resolve(specifier, context, nextResolve) {
    try {
      return nextResolve(specifier, context);
    } catch (err) {
      if (err?.code !== 'ERR_MODULE_NOT_FOUND' || !/^\.{1,2}\//.test(specifier)) throw err;
      return nextResolve(`${specifier}.js`, context);
    }
  },
});

const v = await import('../../src/utils/validate.js');

const INVISIBLE = '​‌‍⁠﻿';
const listing = { title: 'Yonex racket', brand: '', listing_type: 'SELL', price: '500', pickup_area_id: '1', block_no: '', description: 'Lightly used', images: [] };
const need = { title: 'Need a racket', budget: '', duration: '', location: 'ECC', description: 'For a week' };
const person = { name: 'Asha Rao', email: 'asha@gmail.com', password: 'Passw0rd1', confirm: 'Passw0rd1', role: 'SE', joining_date: '2024-01-15' };

const failures = [];
const expect = (label, problem, wantProblem) => {
  const ok = Boolean(problem) === wantProblem;
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${label}${ok ? '' : `  (got ${JSON.stringify(problem || 'accepted')})`}`);
  if (!ok) failures.push(label);
};

// Invisible characters are blank for "required" and minimum lengths.
for (const field of ['title', 'description']) expect(`listing ${field} made of zero-width characters is refused`, v.validateListing({ ...listing, [field]: INVISIBLE })[field], true);
expect('listing title "A" padded with zero-width spaces is refused', v.validateListing({ ...listing, title: '​A​​' }).title, true);
expect('listing title with ZWNJ inside a Kannada word is accepted', v.validateListing({ ...listing, title: 'ಕನ್‌ನಡ ಪುಸ್ತಕ' }).title, false);
for (const field of ['title', 'location', 'description']) expect(`need ${field} made of zero-width characters is refused`, v.validateNeed({ ...need, [field]: INVISIBLE })[field], true);
expect('report reason with three visible characters is refused', v.validateReport({ reason: `ab${INVISIBLE}c` }).reason, true);
expect('chat message of zero-width characters counts as empty', v.cleanText?.(INVISIBLE) === '' ? '' : 'not empty', false);

// Phone: only ASCII spaces, hyphens and a leading +91 are removed; anything else is refused.
for (const typed of ['﻿9876543210', '98765 43210', '98765\t43210', '98765\u008543210', '98765‐43210', ' 9876543210']) {
  expect(`phone ${JSON.stringify(typed)} is refused`, v.phoneProblem(typed), true);
}
for (const typed of ['+91 98765-43210', ' 9876543210 ', '98765 43210', '+919876543210']) {
  expect(`phone ${JSON.stringify(typed)} is accepted`, v.phoneProblem(typed), false);
  expect(`phone ${JSON.stringify(typed)} is stored as 9876543210`, v.normalizePhone(typed) === '9876543210' ? '' : v.normalizePhone(typed), false);
}

// Whole rupees in ASCII digits (already the rule; kept as a guard).
for (const price of ['500.00', '५००', '500.5', '1e3', '+500']) expect(`price ${JSON.stringify(price)} is refused`, v.validateListing({ ...listing, price }).price, true);

// Joining date: a real calendar date, not in the future.
for (const date of ['2023-02-29', '2026-13-01', '2099-01-01', '2024-02-30']) expect(`joining date ${date} is refused`, v.validateRegister({ ...person, joining_date: date }).joining_date, true);
expect('joining date 2024-02-29 (leap day) is accepted', v.validateRegister({ ...person, joining_date: '2024-02-29' }).joining_date, false);

// Names: initials without spaces and ZWJ/ZWNJ inside Indic names are names; digits, symbols and links are not.
for (const name of ['K.Ramesh', 'S.R.Krishnan', 'क्‍ष राम', 'ಕನ್‌ನಡ ರಾವ್', "D'Souza", 'Anne-Marie']) {
  expect(`name ${JSON.stringify(name)} is accepted`, v.validateRegister({ ...person, name }).name, false);
}
for (const name of ['K.Ramesh1', 'Ram <b>', '‍Ram', 'Ram‌', 'visit x.com', 'www Ram', 'Ram@home']) {
  expect(`name ${JSON.stringify(name)} is refused`, v.validateRegister({ ...person, name }).name, true);
}

console.log(failures.length ? `\n${failures.length} failed` : '\nall passed');
process.exit(failures.length ? 1 : 0);
