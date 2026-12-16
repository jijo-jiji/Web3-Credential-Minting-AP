# CLAUDE.md

Guide for Claude Code sessions in this repo. Read it before changing anything, and if the code
doesn't match what it says, stop and ask instead of guessing.

## What Immutal is

Immutal is a two-person final year project (FYP). Adam builds the web application; Azizi, the team
lead, builds the blockchain side. The repo started as Azizi's credential-anchoring prototype, and
the FYP system is built inside it.

- **Problem:** Malaysian cold-chain companies keep vaccine and medicine temperature logs in
  spreadsheets or in-house databases, which whoever runs them can change afterwards. Auditors,
  NPRA GDP inspectors and clients can't check that a log is original. Writing every reading to a
  public blockchain would cost a fee per reading and expose the data for good (PDPA).
- **How it works:**
  1. Each saved record gets a salted SHA-256 fingerprint of its canonical JSON (RFC 8785).
  2. At 00:05 Malaysia time, all fingerprints saved the previous day, from every company, go into
     one Merkle tree (RFC 9162). Only the root goes to the sealing contract on Ethereum Sepolia:
     one transaction a day, so cost doesn't grow with data (REQ_NF12). Each record keeps its proof.
  3. Anyone can check a record on a public page, with no account or wallet: Verified, Mismatch,
     or Pending (not sealed yet).
- **Evidence:** on a Nepal dataset of 1,751,014 vaccine-carrier readings, daily sealing needed 223
  transactions. Rewriting the 741 freezing readings to 4.0 °C made all 29 affected days fail
  verification, and every untouched day still verified.
- **Limits, always stated:** it can't detect a change made before a day is sealed, and it can't
  prove a sensor measured correctly. Say "data-minimising", never "privacy-preserving". Scope:
  vaccine and medicine temperature records under NPRA GDP. Halal logistics is out of scope.

## Roles

Each company has its own workspace, and users only see their own company's data (REQ_NF04).
Company Admin (users, roles, product temperature rules, seal history); Operator (imports and
syncs records, corrections, shipments, custody handovers, the operator dashboard); QA Officer
(excursion cases, corrective actions, seal history, GDP reports); Receiver (a hospital, clinic or
pharmacy: sees shipments shared with it, confirms or rejects delivery); Auditor or Inspector (no
account, public verification page only); Scheduler (timed job that starts the daily seal).

## Repo layout

- `core/`: Django project settings and URLs. Settings come from `.env`.
- `credential_api/`: the old credential prototype (`issue/`, `verify/<hash>/`; `abi.json` is the
  OLD credential contract, not the sealing contract). Don't change it.
- `sync_sheet.py`, `Procfile`: prototype Google Sheet sync and the live deploy. Don't change them.
- `coldchain/`: Immutal's FYP modules (Django app).
  - `models.py`: Company, UserProfile (built-in User plus company and role), Product,
    DataLogger, Record, Seal, and RecordImport and ImportRejectedRow for imports.
  - `dashboard.py`, `views.py`, `permissions.py`, `urls.py`: `/api/v1/dashboard/summary/`,
    `/api/v1/products/`, `/api/v1/me/` and `/api/v1/records/imports/`.
  - `record_import.py` (row checks, saving, the fingerprint hook), `spreadsheets.py` (reading
    .csv and .xlsx), `background.py` (the job runner: a thread until TBD-8 is decided).
  - `dates.py`: Malaysia dates. `demo.py`: TC022 demo data for `seed_demo` and the tests.
- `frontend/`: Next.js 16 (App Router, TypeScript, plain CSS). Every API call goes through
  `lib/api.ts`; `next.config.ts` passes `/api/v1/*` and `/api-auth/*` on to Django, and
  `lib/session.ts` asks Django who is logged in. See `frontend/README.md`.
- `docs/`: use-case model (UC001 to UC023, REQ_F101 to REQ_F703, test case IDs) and SRS summary
  (REQ_NF01 to REQ_NF14, open items). Read the entries for anything you build.

## Who builds what

- **Adam (web app):** login, roles and companies (UC001 to UC003); record import from CSV, Excel
  and Google Sheets (UC004, UC005); temperature rules and excursion cases (UC013 to UC016);
  shipments and custody (UC017 to UC020); email alerts, dashboard and GDP reports (UC021 to UC023).
- **Azizi (blockchain):** fingerprints (UC006), daily sealing and seal history (UC008, UC009),
  public verification and certificates (UC010 to UC012), and the sealing contract.
- The Record and Seal tables are shared. In Adam's tasks, write no fingerprint, Merkle or
  blockchain code: leave a TODO that names UC006 or UC008.
- Sealing contract (Solidity 0.8, OpenZeppelin AccessControl): `sealDay(uint32 day, bytes32 root)`
  for `SEALER_ROLE` only, reverting if the day already has a root or the root is zero, emitting
  `DaySealed(day, root, sealer)`; `rootOf(uint32 day)`, zero if unsealed. `day` is the Malaysia date
  as YYYYMMDD. Chain settings stay configurable, because Sepolia may be replaced.
- Planned: `/api/v1/` groups `auth/`, `users/`, `products/`, `records/`, `sheets/`, `seals/`, `cases/`,
  `shipments/`, `dashboard/`, `reports/` and a public, rate-limited `verify/` (to replace the
  prototype's); jobs on Celery Beat with Redis, or cron. Undecided: email provider, PDF and QR code
  libraries, hosting.

## Rules that are never broken

- Records are never edited or deleted (REQ_F206). A mistake is fixed with a new correction record
  linked to the original, with a reason (REQ_F207).
- Only the seal date and the daily Merkle root go on-chain: never a reading, a record field or
  personal data (REQ_NF06).
- The sealer wallet's private key lives only in the server's environment: never in code, the
  repo, the database, logs or the browser (REQ_NF05).
- Status words, exactly: Record `Pending Seal`, then `Sealed`. Seal `Pending`, then `Confirmed`,
  or `Failed` after 3 retries 10 minutes apart (its records move to the next seal); `No records`
  for a day with nothing saved. Shipment `Created`, `In Transit`, `Arrived`, then `Delivered` or
  `Rejected`. Excursion case `Open`, `Under Investigation`, `Action Pending`, `Closed`,
  `Closed (False Alarm)`.

## Conventions

- **API:** JSON in UTF-8 under `/api/v1/`. Timestamps ISO 8601 with +08:00. A date is `YYYY-MM-DD`
  and means the Malaysia date (`TIME_ZONE = 'Asia/Kuala_Lumpur'`, `USE_TZ = True`; use
  `coldchain/dates.py`). Session login. Every endpoint checks role and company (REQ_NF04).
- **UI (SRS 3.1):** top bar with Immutal, company, user's name and role, and Log out; side menu
  with only the role's pages; status badges always show their words (amber: Pending Seal,
  Pending; green: Sealed, Confirmed, VERIFIED; red: MISMATCH, Failed); validation messages next to
  their field, system errors in a top banner; confirm anything that can't be undone; lists sort,
  filter and page 25 rows; dates DD/MM/YYYY HH:mm in Malaysia time; temperatures in °C with one
  decimal; works from 360 to 1920 px wide (public verify page phone-first); English, kept ready
  for Bahasa Melayu.
- **Code:** put the use case or requirement ID in a comment above the code that implements it.
- **Stack limits:** PostgreSQL 14+ is the target, but SQLite stays for now. Keep Django's built-in
  User: don't change `AUTH_USER_MODEL`.

## FYP1 demo plan

Demo and evaluation window: 30 Dec 2026 to 19 Jan 2027 (the system demo is 30% of FYP1). The
supervisor asked for a thin end-to-end prototype, with the dashboard limited to batch status.
- Adam: app shell and operator dashboard, record import (UC004) and the dashboard on real data,
  all built. Azizi: fingerprints (UC006), daily seal and contract (UC008), public verification
  page (UC010). Everything else waits for FYP2.
- Demo story: import one Nepal logger file, and the dashboard shows the readings pending seal.
  Azizi runs the daily seal by hand, and Last seal turns Confirmed with an Etherscan link. Verify a
  reading: Verified. Change one freezing reading to 4.0 °C in the database and verify again: Mismatch.

## Record import (UC004), built

.csv or .xlsx up to 20 MB (REQ_F201), checked and previewed, then imported in the background with
progress (REQ_NF02). Rejected rows are kept with their reason (REQ_F202); a reading already saved
for the same logger and time is skipped (REQ_F203). UC006 plugs in at `give_fingerprints()`. Demo
data: Mendeley Data "Long-range freeze-preventive vaccine carriers in Nepal: thermal data" (DOI
10.17632/j277dvs69g.1, CC BY 4.0: credit the authors); `convert_nepal_file` turns one logger file
into an import file. Most readings above 8 °C there are idle carriers, not real excursions.

## Commands (Windows)

```powershell
venv\Scripts\activate
python manage.py runserver     # backend at http://localhost:8000
python manage.py seed_demo     # TC022 demo data and logins (DEBUG only); --no-readings: logins only
python manage.py convert_nepal_file "<logger file>.csv"   # a Nepal file, ready to import
python manage.py test
python manage.py check
cd frontend; npm run dev       # frontend at http://localhost:3000
cd frontend; npm run build
```

Open http://localhost:3000 and select Log in (Django's login page, opened through the app until
UC002). For a demo on real data only, start from `seed_demo --no-readings` and import a file.

## Working rules

- Work on a feature branch and open a pull request. Never push to `main`: it may redeploy the live backend.
- Keep `/api/health/` (the landing page checks it), `/api/v1/issue/`, `/api/v1/verify/<hash>/`,
  `sync_sheet.py` and the Procfile deploy working.
- Never commit `.env`, `.env.local`, `google_credentials.json`, `db.sqlite3`, `node_modules` or `.next`.
- Don't build FYP2 features, or anything outside the task, without asking.
