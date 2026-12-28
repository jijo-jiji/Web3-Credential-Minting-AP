# Immutal web app

The Next.js front end for Immutal: the app shell (top bar and role-based side menu), the
operator dashboard, **UC022 View Operator Dashboard** (REQ_F702), and record import,
**UC004 Import Temperature Records** (REQ_F201 to REQ_F203). It runs on real data from the
Django backend. A mock mode with fake figures is there for working on the frontend without Django.

What works now:

- Top bar with the company, the logged-in user's name and role, and Log out (SRS 3.1)
- Side menu that shows only the pages of the user's role, and pages that open only for it
- Dashboard with the six cards from REQ_F702, filters by date and product, and links from each
  card to its list
- Empty state and loading error state from TC022.2
- The "Alert not delivered" banner (REQ_F701) and the "No rule set" warning (REQ_F503)
- Import records: file check with a preview of the first 10 rows, confirmation, progress,
  summary, and the rejected rows with their reasons, paged and as a CSV download
- Layout that works from 360 px wide (REQ_NF10)

What is still a stand-in:

- **Login.** The login screen takes a username and password, and Django's own session login checks
  them. The rest of UC002 comes later: login by email, the lock after 5 failed tries, and
  resetting a forgotten password.
- **Cards.** Excursion cases, shipments and alerts come in FYP2, so those cards show 0.
- **Other pages.** Every menu page except the dashboard and Import records says it isn't built yet,
  and what it will do.

## Run it

You need Node.js 20 or later, and the Django backend running (from the repo root:
`python manage.py runserver`, after `python manage.py seed_demo` for the demo logins).

```bash
npm install
cp .env.example .env.local
npm run dev
```

Open http://localhost:3000 and log in. You land on your role's home page: the dashboard for an
operator. The form sends the username and password to Django's session login at
`/api-auth/login/`, and Log out logs you out of Django.

`DJANGO_API_URL` in `.env.local` says where Django runs. The browser calls `/api/v1/...` and
`/api-auth/...` on the Next.js address, and `next.config.ts` passes them on to Django, so Django
needs no CORS setup and the session cookie belongs to the app. On each page the server also asks
Django who is logged in (`GET /api/v1/me/`). If Django can't be reached, a red banner says so
and the dashboard shows its loading error, with Retry.

Logging in and out, and importing, send forms to Django, so Django must trust the frontend's
address. With `DEBUG=True` it trusts `http://localhost:3000`. If the frontend runs anywhere
else, add its address to `CSRF_TRUSTED_ORIGINS` in the backend's `.env`, for example
`CSRF_TRUSTED_ORIGINS=http://localhost:3001`. Without it, the login screen and the import page
say that the server didn't accept the login or the upload.

## Mock mode

Set `NEXT_PUBLIC_USE_MOCK=true` in `.env.local` and restart `npm run dev`. The dashboard then
shows the fake figures of `lib/mock.ts`, everyone is the mock operator, and a "Mock data" label
shows in the top bar. Importing needs Django either way. To see another role's menu in mock
mode, set `NEXT_PUBLIC_MOCK_ROLE` to `company_admin`, `qa_officer` or `receiver`.

### Try the dashboard's test cases

The filters live in the URL, so you can open each test state directly.

| What | URL | Test case |
|---|---|---|
| Normal day | `/dashboard?date=2027-03-02` | TC022.1 step 1: 216 imported, 216 pending, last seal 01/03/2027 Confirmed, 2 open cases, 3 shipments |
| Card link | Select "Open excursion cases" | TC022.1 step 2: opens `/excursions?status=open` |
| Product filter | `/dashboard?date=2027-03-02&product=HBV-01` | TC022.1 step 3: figures change to HBV-01 only |
| No data yet | `/dashboard?mock=empty` | TC022.2 step 1: every card shows 0 with "Import your first file to get started." |
| Loading error | `/dashboard?mock=error` | TC022.2 step 2: "Dashboard data could not be loaded." with Retry and no figures |
| Warnings | `/dashboard?date=2027-03-02&mock=warnings` | Both banners and a "Not delivered" alert |

The "Test state" picker on the page does the same as `?mock=`. It only shows in mock mode.

With real data, log in as `coldlink.operator` after `seed_demo` to see the TC022.1 figures on
`/dashboard?date=2027-03-02` (0 cases and shipments until FYP2), and as `medichill.operator` for
TC022.2 step 1. Stop Django for step 2.

### The endpoint the dashboard calls

`GET /api/v1/dashboard/summary/?date=2027-03-02&product=HBV-01`

`date` is a day in Malaysia time. `product` is optional; leave it out for all products.
The answer must look like this (the full type is `DashboardSummary` in `lib/types.ts`):

```json
{
  "date": "2027-03-02",
  "product": null,
  "records_imported_today": 216,
  "records_pending_seal": 216,
  "last_seal": {
    "date": "2027-03-01",
    "status": "Confirmed",
    "record_count": 228,
    "tx_url": "https://sepolia.etherscan.io/tx/0x..."
  },
  "open_excursion_cases": 2,
  "active_shipments": 3,
  "recent_alerts": [
    {
      "case_id": "EXC-2027-0012",
      "product_code": "INS-01",
      "temperature_c": 9.4,
      "location": "Cold Room A",
      "sent_at": "2027-03-02T09:42:00+08:00",
      "delivered": true
    }
  ],
  "warnings": { "alert_not_delivered": false, "readings_without_rule": 0 }
}
```

`last_seal` is `null` when the company has no seal yet. Its `status` is one of the seal states
in the SRS: `Pending`, `Confirmed`, `Failed` or `No records`. `record_count` counts only the
user's own company's records in that seal. For a `Failed` seal it counts their records that weren't
sealed and go into the next seal, and a company with none of those doesn't see the failure.

The products filter calls `GET /api/v1/products/`, which returns `[{ "code": "HBV-01", "name": "Hepatitis B vaccine" }]`.

## Where things are

```
app/
  layout.tsx                 fonts and global styles
  page.tsx                   sends each user to their role's home page, or to Log in
  login/page.tsx             the login screen (UC002), over Django's session login
  verify/page.tsx            public record verification (UC010): no login; ?id=REC-... checks at once
  (app)/layout.tsx           app shell: top bar and side menu of the logged-in user
  (app)/dashboard/page.tsx   the dashboard page
  (app)/import/page.tsx      the Import records page (UC004)
  (app)/[...section]/        placeholder for menu pages not built yet
components/
  TopBar.tsx, SideMenu.tsx   the shell; MenuIcon.tsx has the menu's icons
  login/                     the login form, and the example log beside it
  ConfirmDialog.tsx          asks before anything that can't be undone
  StatCard.tsx               one dashboard card
  StatusBadge.tsx            status badges (amber, green, red)
  dashboard/                 the dashboard's view, filters and loading cards
  import/                    the import page's steps and tables
  verify/                    the verification form and result
lib/
  api.ts                     every call to Django goes through here
  session.ts                 who is logged in, asked from Django for each page
  mock.ts                    fake data and test states for mock mode
  nav.ts                     side menu per role, and who can open what
  format.ts                  date, time, temperature and file size formats
  types.ts                   the shapes of the data
```

To build another page, for example Records, add `app/(app)/records/page.tsx`. It takes over
from the placeholder.

## Notes

- The date picker shows dates in the browser's own format. A browser set to English (US)
  shows MM/DD/YYYY; one set to Malaysia or UK English shows DD/MM/YYYY. Every other date
  in the app is DD/MM/YYYY.
- The demo seal's Etherscan link (from `seed_demo`) opens Etherscan but finds no transaction.
  Real seals replace it.
