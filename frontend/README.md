# Immutal web app (starter)

The Next.js front end for Immutal: the app shell (top bar and role-based side menu) and the
operator dashboard, **UC022 View Operator Dashboard** (REQ_F702). It runs on fake data until
the Django endpoint is ready, then switches to the real API with one setting.

What works now:

- Top bar with the company, the user's name and role, and Log out (SRS 3.1)
- Side menu that shows only the pages of the user's role
- Dashboard with the six cards from REQ_F702, filters by date and product, and links from each
  card to its list
- Empty state and loading error state from TC022.2
- The "Alert not delivered" banner (REQ_F701) and the "No rule set" warning (REQ_F503)
- Layout that works from 360 px wide (REQ_NF10)

What is still fake:

- **Login.** `lib/session.ts` signs everyone in as a mock operator until UC002 is built.
- **Data.** `lib/mock.ts` holds the figures from TC022.1 until the Django endpoint exists.
- **Other pages.** Every menu page except the dashboard shows "This page is still to be built".

## Run it

You need Node.js 20 or later.

```bash
npm install
cp .env.example .env.local
npm run dev
```

Open http://localhost:3000. You land on the dashboard as the mock operator.

## Try the test cases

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

To see another role's menu, set `NEXT_PUBLIC_MOCK_ROLE` in `.env.local` to `company_admin`,
`qa_officer` or `receiver` and restart `npm run dev`.

## Switch to real data

1. Run the Django backend (from the repo root: `python manage.py runserver`).
2. In `.env.local`, set `NEXT_PUBLIC_USE_MOCK=false` and `DJANGO_API_URL` to where Django runs.
3. Restart `npm run dev`. The "Mock data" label in the top bar disappears.

Pages that send changes, such as Import records, also need Django to trust the frontend's
address. With `DEBUG=True` it trusts `http://localhost:3000`. If the frontend runs anywhere else,
add its address to `CSRF_TRUSTED_ORIGINS` in the backend's `.env`, for example
`CSRF_TRUSTED_ORIGINS=http://localhost:3001`. Without it, the upload fails with
"Your account can't import records for this company."

The browser calls `/api/v1/...` on the Next.js address, and `next.config.ts` passes the call on
to Django. So Django needs no CORS setup, and the session cookie works once login exists.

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
user's own company's records in that seal.

The products filter calls `GET /api/v1/products/`, which returns `[{ "code": "HBV-01", "name": "Hepatitis B vaccine" }]`.

## Where things are

```
app/
  layout.tsx                 fonts and global styles
  page.tsx                   sends each role to its home page
  login/page.tsx             placeholder until UC002
  (app)/layout.tsx           app shell: top bar and side menu
  (app)/dashboard/page.tsx   the dashboard page
  (app)/[...section]/        placeholder for menu pages not built yet
components/
  TopBar.tsx, SideMenu.tsx   the shell
  StatCard.tsx               one dashboard card
  StatusBadge.tsx            status badges (amber, green, red)
  dashboard/                 the dashboard's view, filters and loading cards
lib/
  api.ts                     every call to Django goes through here
  mock.ts                    fake data and test states
  nav.ts                     side menu per role, and who can open what
  session.ts                 the mock user
  format.ts                  date, time and temperature formats
  types.ts                   the shapes of the data
```

To build a real page, for example Import records, add `app/(app)/import/page.tsx`. It takes
over from the placeholder.

## Notes

- The date picker shows dates in the browser's own format. A browser set to English (US)
  shows MM/DD/YYYY; one set to Malaysia or UK English shows DD/MM/YYYY. Every other date
  in the app is DD/MM/YYYY.
- The fake Etherscan link opens Etherscan but finds no transaction. Real seals replace it.
