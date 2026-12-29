# FYP1 demo runbook

The demo story from CLAUDE.md, step by step, on one Windows laptop with the server's `.env`
holding the Sepolia settings (`python manage.py check_chain` says "Ready to seal.").

Rehearsed on 26/12/2026 against ImmutalSeal on an in-memory chain, through the real UI: a
2,880-reading logger file imported, sealed in one try, VERIFIED, then MISMATCH after a
freezing reading was set to 4.0 °C, while an untouched reading stayed VERIFIED.

## With buttons, no terminal

1. Double-click `Start demo.bat` in the project folder. It opens the web app and the demo control
   page, http://127.0.0.1:8000/demo/ (admin login). Keep its window open; press Enter in it to stop.
2. The day before: import the file on the Import records page. Don't press Seal.
3. On the demo day, on the demo control page: **Check connection**, **Seal**, **View on Etherscan**,
   **Open dashboard**, then **Verify** a reading, **Change to 4.0 °C**, reload Verify, and
   **Put original back**. **Check the whole day** also finds deleted records.

The page works only with `DEBUG` on and for a superuser. Use 127.0.0.1 for it, not localhost, or its
login replaces the web app's. The steps below are the same demo in a terminal, as a backup.

## Three things to know first

- **Every date can be sealed once, forever.** Don't seal a date you need later. A rehearsal on
  Sepolia uses up its date.
- **The dashboard's Last seal card shows seals dated before the day you look at** (a seal of
  day D normally runs at 00:05 on D+1). After sealing today's records, today's dashboard still
  says "No seals yet"; it shows on tomorrow's. So the demo imports the day before and seals
  "yesterday", exactly as the 00:05 job would.

- **Rehearse with a different Nepal logger file than the demo's.** The import skips a reading it
  already has (same logger and time, REQ_F203), so a file imported in the rehearsal adds nothing
  on the demo day if the database is the same.

## Once, before the demo

```powershell
venv\Scripts\activate
python manage.py migrate
python manage.py seed_demo --no-readings      # logins only; password immutal-demo
python manage.py createsuperuser              # for the admin's Record list (record IDs)
python manage.py convert_nepal_file "<Nepal logger file>.csv"
python manage.py check_chain                  # must end with "Ready to seal."
```

Don't use `seed_demo` with readings on the demo database: its stand-in seal isn't on any chain,
so its records verify as MISMATCH.

## The day before the demo (D-1)

1. `python manage.py runserver` and, in `frontend`, `npm run dev`.
2. Open http://localhost:3000, log in as `coldlink.operator`, Import records, choose the
   `... import.csv` file, Check file, Import, confirm. Wait for Done.
3. Don't run `seal_day` today.

## On the demo day (D)

1. **Dashboard** (logged in as `coldlink.operator`): Records pending seal shows the readings with
   the amber Pending Seal badge. Say: the scheduler seals yesterday at 00:05; I'll run it by hand.
2. **Seal**, in a terminal:
   ```powershell
   python manage.py seal_day --retries 0
   ```
   It prints `Seal <D-1>: Confirmed. <n> records, root 0x…, transaction 0x…`.
3. **Dashboard**, refreshed: pending 0; Last seal `<D-1>`, green Confirmed, and
   "View transaction on Etherscan". Open it: one transaction, only a date and a 32-byte root
   (REQ_NF06).
4. **Pick a freezing reading**: http://localhost:8000/admin/coldchain/record/?temperature_c__lt=0
   (superuser login). Copy its Record ID, such as `REC-2026-001500`, and note its number (1500).
5. **Verify**: http://localhost:3000/verify?id=REC-2026-001500 shows VERIFIED with the
   reading (below 0 °C), seal date and transaction. No login, no wallet.
6. **Tamper, as an insider with database access** (the ID number from step 4):
   ```powershell
   python manage.py shell -c "from coldchain.models import Record; Record.objects.filter(pk=1500).update(temperature_c='4.0')"
   ```
7. **Verify again** (reload the page): MISMATCH, now showing 4.0 °C. Then verify any other
   reading of the same day: still VERIFIED. Only the changed record fails.
8. **State the limits**: Immutal can't detect a change made before a day is sealed, and can't
   prove the sensor measured correctly.

To show the verify page on a phone, test beforehand that the phone can open the laptop's
address on the same network; otherwise use the laptop browser's phone view.

## If something goes wrong

- `seal_day` fails: it prints why. With `--retries 0` nothing is retried; run the same command
  again, it never sends a second transaction for a day already on-chain.
- Verify says "Verification is temporarily unavailable": the RPC in `SEPOLIA_RPC_URL` can't be
  reached. Run `check_chain`.
