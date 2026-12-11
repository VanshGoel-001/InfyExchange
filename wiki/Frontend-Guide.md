# Frontend Guide

The web app is a React 19 single-page application built with Vite 8. Source is in `src/`; everything else at the repository root (`index.html`, `vite.config.js`, `public/`, `package.json`) is build tooling.

## Tech stack

| Package | Version range | Purpose |
| --- | --- | --- |
| `react`, `react-dom` | ^19.3 | UI |
| `react-router-dom` | ^7.18 | Client-side routing (`BrowserRouter`) |
| `vite`, `@vitejs/plugin-react` | ^8.3 / ^6.1 | Dev server and bundler |
| `lucide-react` | ^1.48 | Icons |
| `@neon/config`, `@neon/env` | ^1.14 / ^2.1 | Used by the root `neon.ts` Neon project config, not by the UI |

There is no TypeScript, state-management library, CSS framework, linter or test runner configured for the frontend. Styling is one global stylesheet, `src/style.css` (~43 KB).

## Entry points

- `index.html` → `src/main.jsx` → renders `<App/>` and imports `style.css`.
- `src/app/App.jsx` composes `ErrorBoundary → AuthProvider → BrowserRouter → Routes` and defines the `Protected` route guard.

## Routes

| Path | Component (file) | Access |
| --- | --- | --- |
| `/` | `HomePage` | public: search, the type tiles (Sell, which opens the posting form, then Buy, Rent and Pick up free; Borrow is in Browse's type filter), the hero's two cards (admin-pinned listings first, then the newest with a photo; hidden on phones), latest listings, open requests |
| `/login`, `/register` | `AuthPage` | public; `?next=` follows between the two |
| `/forgot-password`, `/unsubscribe` | `AccessPages.jsx` | public |
| `/listings` | `browse/ListingsPage` | public: filters live in the address |
| `/listings/new` | `PostingPage` | login: three steps with a live preview |
| `/listings/:id` | `DetailPage` (`MarketplacePages.jsx`) | public; login and a confirmed email to enquire |
| `/needs`, `/needs/new` | `NeedsPage`, `PostingPage need` | public list; login to post or offer |
| `/night` | `night/NightPage` | public: snacks only, food courts, a device-held order |
| `/inbox`, `/inbox/:key` | `inbox/InboxPage` | login: enquiries and offers, chat, the deal panel (`:key` is an enquiry id or `offer-<id>`). While an enquiry waits, its owner gets Accept and Decline in place of the message box; Decline opens the reply choices in the deal panel (a sheet on phones) |
| `/me`, `/me/settings/:section` | `me/SettingsPage` | login: profile, account, notifications, your data |
| `/me/listings`, `/me/requests` | `me/MyPostsPage` | login |
| `/admin`, `/admin/:tab` | `AdminPage` | admin: overview, members, listings (with Pin to Home / Unpin; a third pin asks which to replace through `useDialogs().choose`), requests, categories, removed, pickup areas, food courts, reports, failed emails, log |
| `*` | `NotFoundPage` | public |

Old addresses redirect, because emails and bookmarks use them: `/activity` to `/inbox`, `/chats/:id` to `/inbox/:id`, `/profile` and `/complete-profile` to `/me`, `/my-listings` to `/me/listings`, `/my-needs` to `/me/requests`. A redirect on first load must not cancel the session check, which is why `api.me` is sent with `keep: true`.

`Protected` waits for the auth bootstrap (`loading`), redirects anonymous users to `/login?next=...`, and shows "Admins only" to a member on an admin route. This is a convenience only: every protected API route re-checks on the server. Inbox, posting, You, admin and Night are loaded on demand.

## Authentication state (`context/AuthContext.jsx`)

- State: `token` (initialised from `localStorage['infy_token']`), `user`, `loading`.
- On mount / token change: if a token exists, `api.me(token)` loads the profile; failure clears the token.
- `login(credentials)`: `POST /auth/login`, stores the token, then loads the profile and returns it.
- `logout()`: removes the token and user (client-side only; the JWT remains valid until it expires).
- Listens for the window event **`auth:expired`**, which `api.js` dispatches on any `401`, to clear state globally.
- `loginWithGoogle(credential)`: `POST /auth/google` with the ID token Google's button returned, then the same token and profile steps as `login`.
- Exposed through `useAuth()`: `{token, user, loading, login, loginWithGoogle, logout, setUser}`.

The registration form calls `api.register(...)` and immediately `login(...)` with the same credentials, then navigates to `/listings`. After a Google sign-in the app goes to `/complete-profile` when `user.profile_complete` is false, otherwise to `/listings`.

### Vocabulary

Screens use plain words, never API codes: a *need* is a **request** ("Post a request", "My requests"), an *interest* is an **enquiry**, a *listing* is an **item**. All value-to-text mapping lives in `utils/labels.js`.

## API client (`services/api.js`)

`request(path, {token, body, headers, ...fetchOptions})`:

- Base URL: `import.meta.env.VITE_API_BASE_URL || '/api'`.
- Adds `Content-Type: application/json` except for `FormData` bodies (the browser sets the multipart boundary) and attaches `Authorization: Bearer …` from the `token` option or `localStorage`.
- On a non-2xx response: a `401` removes the stored token and fires `auth:expired`; the body is parsed and thrown as `ApiError(message, status, details, fields)`. The backend reports validation problems as `"field: message"` strings (one, or a list); they are flattened into `message` and also split into a `fields` map so forms can show each one under its field. `5xx` responses become a generic "Something went wrong on our side" message (except `503` with a text `detail`, used for "Google sign-in is off"), and a network failure becomes "Could not reach InfyExchange...".
- **GET requests retry once**, after a short backoff, when the network drops, the deadline passes or the server answers 5xx. **Writes are never retried automatically.**
- **Deadline:** every call is aborted after **8 s** (120 s for `FormData` uploads) and fails as `kind: 'timeout'`, so a lost answer can never leave a form busy forever. A caller's own `signal` still cancels the request.
- **Reads stop when the page changes:** `RouteWatcher` (in `components/Guards.jsx`) calls `abortPendingReads()` on every path change, so a slow answer for the page someone has left can never fill in (or fail on) the one they are on.
- `ApiError` has a `kind` (`offline`, `network`, `timeout`, `server`, `auth`, `forbidden`, `notfound`, `invalid`, `conflict`, `limited`, `other`) and a `ref` (the server's request id, read from `X-Request-ID`).
- **`safe(promise)` never throws.** It answers `{ ok, data, error }` where `error` is `{ kind, message, status, ref, fields }`; a request cancelled on purpose answers `{ ok: false, aborted: true }` and is ignored. `useLoad(fetcher, deps)` builds on it and tells the three states apart: `loading` (skeleton), `ready` (real data, which may be an empty list) and `failed` (`error` set; the last good `data` is kept so the page can stay on screen with one line).
- `utils/messages.js` is the only place failure wording lives (`failureCopy(error, context)`): "Couldn't load listings. Retry", "Unavailable. Retry" (stat cards, whose value shows "—"), "Couldn't post. Details saved. Retry", "Couldn't send. Try again", "Couldn't load. Retry" (bell), "Not sent. Tap to retry" (chat), "Search unavailable. Retry", "Something went wrong. Retry", "Please log in again.", "You're offline. Retry" (the Retry is the way back once the connection returns), "No access.". Problems a person can fix (a bad value, a duplicate, "slow down") keep the server's own plain wording. No status codes or log text are ever shown.
- **One failure, one place:** `InlineError` (one line plus one action, in place) and `SectionBoundary` (a render crash shows only inside its own block, with Retry) live in `components/Section.jsx`. Admins also see a small copyable `Ref …`; members never do. A failed submit keeps everything typed (`useForm` exposes `failure` and `resubmit`) and `FormError` shows the line next to the button.
- **Never turn a failure into 0 or an empty list.** `items === null` means "not loaded yet"; an empty array is a real answer. The empty message only shows after a successful load.
- **Session and access:** a `401` sends the person to `/login?next=<page>` (only a path on this site is accepted, see `utils/redirect.js`) with "Please log in again." once; a `403` or an admin page without the role shows "No access.", except a `403` from log in or Google sign-in (a deactivated account), whose server line "Account is deactivated. Contact an administrator." is shown on the form; an unknown listing is the standard "could not be found" message, and so is a listing or conversation URL whose id cannot exist (letters, 0, past 2 147 483 647: `isRecordId` in `utils/validate.js`; no request is sent). Logging out in one tab logs out every other open tab (`AuthContext` follows the `infy_token` storage event). An open chat whose enquiry is gone (`404`: the listing or an account was removed) stops polling and says the chat has ended. `OfflineBanner` shows a small non-blocking "You're offline."
- **Paging:** `requestAll()` backs `myListings`, `myNeeds`, `sent` and `received`. The API returns 20 rows unless told otherwise and at most 100, so it asks 100 at a time until a page comes back short (up to 20 pages).

`api` exposes one function per endpoint (auth, listings, needs, interests, summary, admin). Useful gaps to know about: there is no wrapper for `DELETE /needs/{id}` (so users cannot delete their own needs from the UI; the "My requests" page is read-only), and there is no way to respond to a need (the API has no endpoint for it), so the need card is display-only.

## Pages and components

| File | Contents |
| --- | --- |
| `components/Layout.jsx` | `Sidebar` and `AccountLayout` (side menu + content), still used by the account, chat and admin pages. The top bar, tab bar and footer now come from the app shell. |
| `components/NotificationBell.jsx`, `NotificationRow.jsx` | The bell. Badge and list both read one server answer (`GET /notifications?limit=20`), so they agree; the badge is hidden at 0. The header ("Notifications", "Mark all read" only when something is unread, "Clear all" with an inline "Clear all? Yes / No") stays fixed while the list scrolls (thin scrollbar). Rows: initials circle (a clock for expired/closed notices), a title of at most two lines with only the name emphasised, one muted line (listing title or a plain-text preview), relative time, a blue dot when unread, and × to delete. Wording is built from structured fields by `utils/notifications.js`; a notification with no usable sender is not shown. Tapping a row marks it read, goes to the chat, enquiries page or listing, and closes the panel; Esc, an outside click or any page change also close it. A failed load shows "Couldn't load notifications" with Retry. The panel is 360px wide, anchored under the header and right-aligned to the bell with a caret; on phones it is a full-width sheet next to the menu button |
| `components/Gallery.jsx` | `Gallery` (detail page photos: fixed 4:3 frame with the whole picture shown, thumbnails, full-screen viewer with arrows, Escape and tap-to-zoom; "no photo" placeholder with the category icon) |
| `components/Cards.jsx` | `ProductCard` (listing tile: fixed 4:3 photo frame, then badge, title held to 2 lines, price, condition, place) and `NeedCard` (display only) |
| `components/Ui.jsx` | `Banner`, `Pill` (badge), `Field` (label + control + hint/error), `PasswordInput`, `FormError`, `Flash` (one-time success note passed via router state), `Toast` (floating confirmation card: icon, title, message, close button and a countdown bar that pauses on hover or focus; passed as `navigate(path, { state: { toast: { title, message } } })`, shown by `Header`, hides itself after 12 s and clears the history entry so a refresh does not repeat it; used after registration to say the person will be emailed about every enquiry and to check spam if it does not arrive, and after a password change; the registration text is `ENQUIRY_NOTICE` in `AuthPage.jsx`. Google sign-in shows no toast and sends no email), `TipBox` |
| `components/GoogleButton.jsx` | Loads Google's script and renders its button; renders nothing without `VITE_GOOGLE_CLIENT_ID` |
| `hooks/useForm.js` | Form state: errors appear after blur or submit, server field errors are mapped to fields and cleared on edit, submit is locked while busy, the first invalid field is focused |
| `components/ErrorBoundary.jsx` | Class `ErrorBoundary` (render-error fallback with reload button) and `SkeletonCard` loading placeholder |
| `pages/AuthPage.jsx` | Login/register form with inline validation, the Google button, and a role dropdown with no pre-selected value |
| `pages/CompleteProfilePage.jsx` | One-time phone, role and joining date after the first Google sign-in |
| `pages/MarketplacePages.jsx` | `Filters` sidebar, `ListingsPage`, `DetailPage` (`Gallery`: swipeable 4:3 photo strip, dots and counter on phones, arrows and thumbnails on larger screens, keyboard arrows, tap to enlarge; on phones the order is photos, badge/title/price, key details, poster and enquiry, description (4 lines, "Read more"); specs, and a side panel that adapts: own item / unavailable / log in / finish profile / enquiry form / sent) |
| `pages/PostingPage.jsx` | One form for both items and requests; shows the price only when it applies; validates with `utils/validate.js`; `AbortController` plus `useForm`'s busy lock prevent double submits; warns on tab close during submission |
| `pages/NeedsPage.jsx` | Need browsing with filters |
| `pages/AccountPages.jsx` | `ProfilePage` (with inline edit of role and joining date), `ActivityPage` (+ `Requests`, `SentRequests`, `ContactReveal`), `MyListingsPage`, `MyNeedsPage` |
| `pages/AdminPage.jsx` | Tabbed admin console: Overview (count cards that open the tab they count, "needs attention" row, latest 5 log entries), Members (compact rows, tap-to-copy phone, confirmation before Make admin / Deactivate), Listings, Needs, Pickup areas, Reports, Failed emails, Admin log |
| `pages/NotFoundPage.jsx`, `pages/HomePage.jsx` | Misc |
| `utils/filters.js` | `applyClientFilters(items, filters)` – mirrors backend semantics for `…/me` lists |
| `utils/labels.js` | **Single source of truth** for enum to text (categories, types, conditions, roles, statuses), plus price and date formatting. Add a value here when the backend gains one |
| `utils/validate.js` | Client-side rules that mirror the backend's limits (`LIMITS`), and `splitServerError` |

### Filtering

- Public lists (`/listings`, `/needs`) send filters to the server (`search`, `category`, `listing_type`, `condition`, `pickup_area_id`, `block_no`, `min_price`, `max_price`, `need_type`) with `limit=100`.
- "Mine" views fetch everything the API returns for `/…/me` (default page size 20) and filter in the browser with `applyClientFilters`: enum fields (`category`, `listing_type`, `condition`, `need_type`) match exactly; `search` is a title substring; `pickup_area_id` and `block_no` match exactly; prices are numeric bounds.
- Filters live in the URL query string on the listings page, so views are shareable and the back button works.

### Contact reveal

`ContactReveal` fetches `/interests/{id}/contact` only when the user clicks **Show contact details**, then shows `mailto:`/`tel:` links. Nothing sensitive is loaded until then, and the server still enforces acceptance and participation.

### Admin console

`AdminPage` loads data per tab, supports search and a status filter (Members, Listings, Needs), shows placeholder rows while loading and a retry button if a tab fails to load, and performs: activate/deactivate user, grant/revoke admin, set listing status, delete listing, delete need, plus read-only audit log. Success/failure messages appear as a banner above the tabs, and the tabs are real buttons (keyboard-reachable). Rights are enforced on the server; the page also redirects non-admins client-side.

## The redesign

Screens use the design tokens in `src/styles/tokens.css` and the components in `src/components/ui/` (import them as `ui/index.js`: on Windows a bare `../ui` resolves to `Ui.jsx`). What is left of `src/style.css` styles the pickers, the offer panel, the notification list and the admin tables.

- **Shell** (`components/shell/`): `AppShell` is the layout route around every page. It mounts the top bar, phone tab bar, footer, toast and offline notice once, and sets `data-page` so each page family can follow its artboard. Night, posting, admin and the sign-in screens draw their own header. Every screen has a way back to Home: the top bar's menu starts with Home on laptops, and on phones the listing and chat pages, which hide both bars, carry their own Home button. After posting a listing or a request the finished form is replaced in history, so Back returns to the page before posting; the listing's success message links to Home and Your posts, and its back arrow goes Home when the previous page would be the form or another site.
- **Shared form controls** are skinned in `styles/forms.css`. Browser `confirm` and `prompt` are replaced by `ConfirmDialog` and `useDialogs`.
- **Browse** (`pages/browse/`): a rail on desktop (collapsible), a bottom sheet below 1024 px that applies with one button. Counts come from `GET /listings/facets` and are left out if it cannot answer. Delayed controls read the address at the time they fire.
- **Night Cravings** (`pages/night/`): a section of its own, not a dark mode. The header switch opens and closes it; `data-theme="night"` is set only while it is open. Only snack subcategories show (`utils/night.js`). The order is kept on the device and sends one enquiry per item, each with its own Idempotency-Key. Food courts come from `GET /food-courts`; `utils/foodCourts.js` works out what is open in India time.
- **Hearts** on cards are kept on the device (`utils/saved.js`): the API has no saved items.
- **Inbox** (`pages/inbox/`): one block per person (matched by name and photo, because sent enquiries carry no member id), with each enquiry or offer under it showing the listing photo, full title, a state chip and the time. It has a search box. Chats are still one per enquiry; a single thread per person is tracked in issue #113.
- **Unread count** on Inbox: `utils/unread.js`, refreshed once a minute. It counts unread messages and enquiries waiting for your answer. A bell item for a new or declined enquiry opens that enquiry, and the listing page remembers an enquiry you already sent (from `GET /interests/sent`) and links to the chat once it is accepted.

## Build and configuration

### Scripts

| Command | Effect |
| --- | --- |
| `npm run dev` | `vite --host 127.0.0.1` |
| `npm run build` | `vite build` → `dist/` |
| `npm run preview` | Serve `dist/` locally |

### Dev proxy

`server.proxy: { '/api': 'http://127.0.0.1:8000' }`.

### Build-time API URL validation

`vite.config.js` reads `VITE_API_BASE_URL` (from `.env*` files or the process environment – dashboard/CI values win). In **production mode only** it:

- warns if unset (the app will call `/api` on its own origin),
- throws if the value ends with `/`,
- throws if it does not end with `/api`.

The Pages workflow adds a stricter regex check (`^https://[^/]+/api$`). The value is inlined at build time, so changing it requires a new build and deploy.

### Generated `dist/_headers` (Cloudflare Pages)

The `infyexchange:spa-headers` plugin (build only) writes `_headers` after bundling:

- All routes: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy` disabling camera, microphone, geolocation, payment.
- A CSP that allows `'self'` scripts; styles from `'self'` and Google Fonts; fonts from `fonts.gstatic.com`; images from `'self'`, `data:` and `https://res.cloudinary.com`; `connect-src 'self'` plus the **origin of the configured API URL**; `frame-ancestors 'none'`, `object-src 'none'`, `base-uri`/`form-action 'self'`, and `upgrade-insecure-requests` when the API is HTTPS and the policy is enforced (browsers ignore that directive in a report-only policy and log a console error on every page).
- It is emitted as **`Content-Security-Policy-Report-Only`** while `CSP_ENFORCE = false` in `vite.config.js`; flip the constant to enforce after a clean burn-in ([Security](Security.md#browser-side-controls-spa)).
- `/assets/*`: `Cache-Control: public, max-age=31536000, immutable`; `/index.html`: `no-cache`.
- HSTS is present only as a commented-out template.

### `public/_redirects`

`/*  /index.html  200` – the SPA fallback so deep links such as `/listings/12` or `/admin` reach React Router instead of a Pages 404.

## Conventions and pitfalls

- **Formatting is mixed.** `App.jsx`, `AuthContext.jsx`, `Cards.jsx`, `Ui.jsx` and `HomePage.jsx` are written as dense, minified-style one-liners; `Layout.jsx`, `PostingPage.jsx`, `MarketplacePages.jsx`, `AdminPage.jsx` and `api.js` are conventionally formatted. When you touch a dense file, consider reformatting it in the same commit to keep diffs reviewable.
- **Enum strings are duplicated** in several pages (`CATEGORIES`, listing types, conditions). If the backend enums change, search `src/` for the old values.
- **Client validation duplicates the server rules** (lengths, 5 images, 5 MB, MIME types, block 1–100, photo width of at least 600 px). The server is authoritative; keep both in sync when limits change (`MAX_IMAGES_PER_LISTING`, `MAX_IMAGE_SIZE_MB`).
- **Never render user content as HTML.** The app relies on React's default escaping; the CSP does not allow inline scripts, but the JWT sits in `localStorage` so an XSS bug would still expose it.
- Dates are shown with `toLocaleDateString()`; server values are UTC.
- Currency is hard-coded as `₹` (whole numbers).

## Accounts release

- `components/Ui.jsx`: `PhoneField` (fixed +91, quiet validation; spread `bind('phone')` into it) and `Avatar` (photo or initials). `Toast` is mounted once, by the app shell.
- `components/VerifyEmail.jsx`: the "confirm your email" box, shown in place of the posting form and the enquiry box while `user.email_verified` is false.
- `pages/ProfileSettings.jsx`: photo, phone (with changes left), password and email cards on the profile page.
- `pages/AccessPages.jsx`: `/forgot-password` and `/unsubscribe`.
- There is no profile gate: `Protected` only checks login (and admin). `/complete-profile` redirects to `/profile`.
- The phone field appears in the listing form, the need form and the enquiry box only while `user.phone` is empty; after a successful post `refreshUser()` hides it for good.
- `AuthContext` adds `refreshUser()` and `replaceToken(token)` (a password change answers with a new token).
- SEO: `public/robots.txt`, `public/sitemap.xml` (static pages only), meta and Open Graph tags in `index.html`, and `X-Robots-Tag: noindex` for listing detail and account pages, generated into `dist/_headers`. Not verified: that a `_headers` path rule applies to routes served through the SPA fallback; check after deploy.

## Categories and the browsing screens

- `utils/categories.js` is the only source of categories on the site: a store that starts with the built-in nine, is replaced by `GET /categories` (loaded once in `App.jsx`), and exposes `useCategories()`, `categoryLabel`, `categoryPath`, `iconOf` (a line-icon element), `suggestCategories`, `searchCategories`, `popularCategories`, `recentCategories` (this device). `utils/categoryIcons.js` maps the icon keys to `lucide-react` components; **never use emoji for categories**.
- `components/CategoryPicker.jsx`: `CategoryPicker` (the posting form field with title-based suggestion chips) and `CategorySheet` (the searchable list, also used by the admin to move a listing). `components/CategoryChips.jsx`: the main and sub rows of chips plus the shared `Chip`.
- No native `<select>` on member screens (choices up to six are `ChoiceGroup` chips). Admin tools keep selects.
- `pages/AdminCategories.jsx`: the Categories tab (search, add, edit, icon grid, reorder, hide, merge).

## Offers, reports, your data

- `components/OfferSheet.jsx`: the "I have this" panel (pick one of your available listings, optional message). `NeedCard` takes a `footer` for that button. `pages/AccountPages.jsx` adds an Offers panel to the Enquiries page and a Delete button (with a reason panel) to My needs. `ReportListing` (in `MarketplacePages.jsx`) is the quiet report link on a listing page; `pages/AdminListingReports.jsx` lists reports in Admin → Reports.
- `pages/ProfileSettings.jsx` `DataCard`: download your data and delete your account. The log-out after deleting happens when the card unmounts, so the person lands on the home page.
- Profile photos now also show in the chat header, enquiry rows and need cards (`Avatar`).
