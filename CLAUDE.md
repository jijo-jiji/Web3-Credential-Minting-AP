# CLAUDE.md

Guide for Claude Code sessions in this repo. Read it before changing anything, and if the code
doesn't match what it says, stop and ask instead of guessing.

## What Immutal is

Immutal is a two-person final year project (FYP): Adam builds the web app, Azizi (team lead) the
blockchain side, inside the repo of Azizi's credential-anchoring prototype.

- **Problem:** Malaysian cold-chain companies keep vaccine and medicine temperature logs that
  whoever runs them can change afterwards, and auditors, NPRA GDP inspectors and clients can't
  check them. Every reading on a public blockchain would cost a fee each and expose data (PDPA).
- **How it works:**
  1. Each saved record gets a salted SHA-256 fingerprint of its canonical JSON (RFC 8785).
  2. At 00:05 Malaysia time, the previous day's fingerprints from every company form one Merkle tree
     (RFC 9162); only its root goes on Ethereum Sepolia, one transaction a day (REQ_NF12). Each
     record keeps its proof.
  3. Anyone checks a record on a public page, no account or wallet: Verified, Mismatch or Pending.
- **Evidence:** 1,751,014 Nepal vaccine-carrier readings needed 223 daily seals. Rewriting the 741
  freezing readings to 4.0 °C failed all 29 affected days; every untouched day still verified.
- **Limits, always stated:** it can't detect a change made before a day is sealed, and it can't
  prove a sensor measured correctly. Say "data-minimising", never "privacy-preserving". Scope:
  vaccine and medicine temperature records under NPRA GDP. Halal logistics is out of scope.

## Roles

Users only see their own company's data (REQ_NF04). Company Admin (users, roles, product rules,
seal history); Operator (imports, syncs, corrections, shipments, handovers, the dashboard); QA
Officer (excursion cases, corrective actions, seal history, GDP reports); Receiver (hospital, clinic
or pharmacy: shared shipments, confirms or rejects delivery); Auditor or Inspector (no account,
public verification page only); Scheduler (timed job that starts the daily seal).

## Repo layout

- `core/`: Django project settings and URLs. Settings come from `.env`.
- `credential_api/`: the old credential prototype (`issue/`, `verify/<hash>/`; `abi.json` is the
  OLD credential contract, not the sealing contract). Don't change it.
- `sync_sheet.py`, `Procfile`: prototype Google Sheet sync and the live deploy. Don't change them.
- `coldchain/`: Immutal's FYP modules (Django app):
  - `models.py`: Company, UserProfile (built-in User plus company and role), Product,
    DataLogger, Record, Seal, and RecordImport and ImportRejectedRow for imports.
  - `dashboard.py`, `views.py`, `permissions.py`, `urls.py`: `/api/v1/dashboard/summary/`,
    `/api/v1/products/`, `/api/v1/me/` and `/api/v1/records/imports/`.
  - `record_import.py` (row checks, saving, the fingerprint hook), `spreadsheets.py` (reading
    .csv and .xlsx), `background.py` (the job runner: a thread until TBD-8 is decided).
  - `fingerprints.py` (UC006), `merkle.py` (RFC 9162 tree), `chain.py` (the sealing contract
    through web3.py), `sealing.py` (UC008 daily seal, and `check_record` for UC010) and
    `verification.py` (UC010 public endpoint).
  - `dates.py`: Malaysia dates. `demo.py`: TC022 demo data. `management/commands/`: `seed_demo`,
    `convert_nepal_file`. `tests/`: one file per module, `test_import.py` for TC004.
- `contracts/`: the sealing contract (`src/ImmutalSeal.sol`, SRS Table 7), its ABI in `abi/`,
  tests on an in-memory chain, and the Remix deploy steps in `contracts/README.md`.
- `frontend/`: Next.js 16 (App Router, TypeScript, plain CSS). Pages in `app/(app)/` (dashboard,
  import) and the public `app/verify/` (UC010), their parts in `components/dashboard/` and `components/import/`. Every API call goes
  through `lib/api.ts`; `next.config.ts` passes `/api/v1/*` and `/api-auth/*` on to Django, and
  `lib/session.ts` asks Django who is logged in. `app/login/` is the login screen, over Django's
  own session login at `/api-auth/login/`. See `frontend/README.md`.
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
- Sealing contract (Solidity 0.8, OpenZeppelin AccessControl): `sealDay(uint32 day, bytes32 root)`,
  `SEALER_ROLE` only, reverts on a second or zero root, emits `DaySealed(day, root, sealer)`;
  `rootOf(uint32 day)`, zero if unsealed. `day` is the Malaysia date YYYYMMDD. Chain settings stay
  configurable, because Sepolia may be replaced.
- Planned: more `/api/v1/` groups (`auth/`, `users/`, `sheets/`, `seals/`, `cases/`, `shipments/`,
  `reports/`, a public rate-limited `verify/`). Undecided: job runner, email, PDF/QR, hosting.

## Rules that are never broken

- Records are never edited or deleted (REQ_F206). A mistake is fixed with a new correction record
  linked to the original, with a reason (REQ_F207).
- Only the seal date and the daily Merkle root go on-chain: never a reading, a record field or
  personal data (REQ_NF06).
- The sealer wallet's private key lives only in the server's environment: never in code, the
  repo, the database, logs or the browser (REQ_NF05).
- Status words, exactly: Record `Pending Seal`, `Sealed`. Seal `Pending`, then `Confirmed`, or
  `Failed` after 3 retries 10 minutes apart (records move to the next seal); `No records` for an
  empty day. Shipment `Created`, `In Transit`, `Arrived`, `Delivered` or `Rejected`. Excursion case
  `Open`, `Under Investigation`, `Action Pending`, `Closed`, `Closed (False Alarm)`.

## Conventions

- **API:** JSON in UTF-8 under `/api/v1/`. Timestamps ISO 8601 with +08:00. A date is `YYYY-MM-DD`
  and means the Malaysia date (`TIME_ZONE = 'Asia/Kuala_Lumpur'`, `USE_TZ = True`; use
  `coldchain/dates.py`). Session login. Every endpoint checks role and company (REQ_NF04).
- **UI (SRS 3.1):** top bar (Immutal, company, user's name and role, Log out); side menu of the
  role's pages; badges show their words (amber: Pending Seal, Pending; green: Sealed, Confirmed,
  VERIFIED; red: MISMATCH, Failed); validation messages by their field, system errors in a top
  banner; confirm what can't be undone; lists sort, filter and page 25 rows; DD/MM/YYYY HH:mm in
  Malaysia time; °C with one decimal; 360 to 1920 px wide (verify page phone-first); English, ready
  for Bahasa Melayu.
- **Code:** put the use case or requirement ID in a comment above the code that implements it.
- **Stack limits:** PostgreSQL 14+ is the target, but SQLite stays for now. Keep Django's built-in
  User: don't change `AUTH_USER_MODEL`.

## FYP1 demo plan

Demo and evaluation window: 30 Dec 2026 to 19 Jan 2027 (the system demo is 30% of FYP1). The
supervisor asked for a thin end-to-end prototype, with the dashboard limited to batch status.
- Built by Adam: app shell, operator dashboard on real data, record import (UC004). Azizi: UC006,
  daily seal and contract (UC008), public verification page (UC010). The rest waits for FYP2.
- Demo story: import one Nepal logger file; the dashboard shows it pending seal. Azizi seals by hand:
  Last seal turns Confirmed with an Etherscan link. Verify a reading: Verified. Set one freezing
  reading to 4.0 °C in the database and verify again: Mismatch.
- Step-by-step commands: `docs/fyp1-demo-runbook.md`. Import the day before and seal "yesterday"
  live: the dashboard's Last seal only shows seals dated before the day it shows.

## Record import (UC004), built

- .csv or .xlsx up to 20 MB (REQ_F201) with logger_id, product_code, location, timestamp and
  temperature_c; previewed, then imported in batches with progress (REQ_NF02). Bad rows are kept
  with their reason (REQ_F202); the same logger and time is skipped (REQ_F203). Unknown products
  are rejected, unknown loggers added. A time without an offset is Malaysia time.
- Jobs run in a thread of the web server (`background.py`) until TBD-8 picks a runner;
  `RUN_JOBS_IN_BACKGROUND = False` runs them inline, as the tests do. An upload waits in
  `MEDIA_ROOT` (`media/`, git-ignored, never served) and is deleted when its import ends.
- `give_fingerprints()` in `record_import.py` calls Azizi's fingerprint code (UC006).
- Demo data: Mendeley Data "Long-range freeze-preventive vaccine carriers in Nepal" (DOI
  10.17632/j277dvs69g.1, CC BY 4.0: credit the authors); `convert_nepal_file` makes an import file.
  Most readings above 8 °C are idle carriers, not real excursions.

## Fingerprints and daily seal (UC006, UC008), built

- Fingerprint: `SHA-256(16-byte salt || RFC 8785 JSON)` of company, type, logger code, product
  code, location, recorded_at (Malaysia time) and temperature in hundredths. No record ID: the
  import saves without reading IDs back, so the fingerprint is made before there is one.
- `python manage.py seal_day [--date YYYY-MM-DD] [--retries N]` seals every Pending Seal record
  saved before the end of that day (default yesterday) into one RFC 9162 tree, sends
  `sealDay(YYYYMMDD, root)`, then saves the tx hash, block and each record's proof
  (`{"index", "size", "path"}`). Retries 3 times, 10 minutes apart (REQ_F303). Safe to rerun.
- Settings (server `.env` only): `SEPOLIA_RPC_URL`, `SEAL_CONTRACT_ADDRESS`, `SEALER_PRIVATE_KEY`,
  optional `CHAIN_ID`, `SEAL_RETRIES`, `SEAL_RETRY_DELAY_SECONDS`.
- `sealing.check_record(record, contract)` gives Verified, Mismatch or Pending (REQ_F402). It
  recomputes the fingerprint from the fields and never trusts the stored one.
- Real-chain tests need `pip install -r contracts/requirements-dev.txt`; without it they skip.

## Public verification (UC010), built

- Page `/verify` (frontend, outside the login shell, phone-first); `/verify?id=REC-2027-000101`
  checks at once. API `GET /api/v1/verify/records/<record ID>/` in `verification.py`: no login,
  30 requests a minute per IP (REQ_NF13, `VERIFY_RATE`; `NUM_PROXIES=1` for the Next.js proxy).
- Record ID: `REC-<year saved, Malaysia>-<database id, 6 digits>`. The admin's Record list shows it.
- Answers with the SCN-10 sentences exactly; 404 "Record not found…"; 503 "Verification is
  temporarily unavailable…" when the chain can't be read, so never VERIFIED unchecked (REQ_F402).
  Only the record asked for (REQ_F406). Reading needs `SEPOLIA_RPC_URL` and
  `SEAL_CONTRACT_ADDRESS` only, no key. Download Certificate (UC012) waits for FYP2.

## Commands (Windows)

```powershell
venv\Scripts\activate
python manage.py runserver     # backend at http://localhost:8000
python manage.py seed_demo     # TC022 demo data and logins (DEBUG only); --no-readings: logins only
python manage.py convert_nepal_file "<logger file>.csv"   # a Nepal file, ready to import
python manage.py check_chain    # read-only: are the chain settings right for the contract?
python manage.py seal_day --retries 0   # seal yesterday now (UC008); --date YYYY-MM-DD for another day
python manage.py check_day --date YYYY-MM-DD   # read-only: were records of a sealed day deleted or changed?
"Start demo.bat"   # starts everything; the FYP1 demo's buttons are at http://127.0.0.1:8000/demo/ (DEBUG, superuser)
python manage.py test; python manage.py check
cd frontend; npm run dev       # frontend at http://localhost:3000 (npm run build to check)
```

Open http://localhost:3000 and log in (username and password; the rest of UC002 is FYP2). Real-data demo:
`seed_demo --no-readings`, then import a file. A second checkout on ports 8001 and 3001 needs
`CSRF_TRUSTED_ORIGINS=http://localhost:3001` in its `.env`.

## Working rules

- Commit on the feature branch: no pull requests, and never touch `main` (it may redeploy the live
  backend), until Adam says otherwise.
- Keep `/api/health/`, `/api/v1/issue/`, `/api/v1/verify/<hash>/`, `sync_sheet.py` and the Procfile working.
- Never commit `.env`, `.env.local`, `google_credentials.json`, `db.sqlite3`, `node_modules` or `.next`.
- Don't build FYP2 features, or anything outside the task, without asking.
- When the work reaches `main`: run `python manage.py migrate` on the live server, give it a
  writable `media/` folder, and set `CSRF_TRUSTED_ORIGINS` to the frontend's address (it's empty
  with `DEBUG` off, so logins and uploads would be refused).
