# Immutal use case model and requirement IDs

Copied from the team's notes on 16 Dec 2026. Built for the Software Test Plan (ISB38104) from the
proposal defence v3 scope. The SRS v1.0 uses the same use case IDs (UC001 to UC023) and
requirement IDs (REQ_F101 to REQ_F703), so the STP traceability stays valid.

## Actors
- **Registered User** (Abstract actor): Parent actor for every user with an Immutal account (company admin, operator, QA officer and receiver). It is linked to Login, so all four roles inherit the Login use case.
- **Company Admin** (Primary actor (human)): Registers the company, manages staff and receiver accounts and their roles, sets the temperature rule for each product and views the seal history.
- **Operator** (Primary actor (human)): Imports or syncs temperature records, adds correction records, creates shipments, records custody handovers and monitors the operator dashboard.
- **QA Officer** (Primary actor (human)): Investigates excursion cases, records corrective actions, views the seal history and generates GDP compliance reports.
- **Receiver** (Primary actor (human)): Hospital, clinic, pharmacy or manufacturer that views the shipments shared with it, verifies them by QR code and confirms or rejects delivery.
- **Auditor / Inspector** (Primary actor (human, no account)): NPRA GDP inspector, auditor or any outside party who verifies records and shipments through the public verification page without an account or crypto wallet.
- **Scheduler** (Primary actor (system, time trigger)): Time-based trigger that starts the daily sealing job every night at the scheduled time (00:05 Malaysia time by default).
- **Ethereum Sepolia (Smart Contract)** (Secondary actor (external system)): The sealing smart contract on the Ethereum Sepolia testnet. It stores one Merkle root per day and returns the stored root when a record is verified.

## Use cases by module

| Module | ID | Use case | Primary actor | Risk priority | Test cases | Requirements |
|---|---|---|---|---|---|---|
| 1. Account Management | UC001 | Register Company | Company Admin | 2 (Low) | TC001.1, TC001.2 | REQ_F101, REQ_F102, REQ_F103 |
| 1. Account Management | UC002 | Login | Registered User (Company Admin, Operator, QA Officer, Receiver) | 3 (Medium) | TC002.1, TC002.2 | REQ_F104, REQ_F105, REQ_F106 |
| 1. Account Management | UC003 | Manage User Accounts | Company Admin | 4 (High) | TC003.1, TC003.2 | REQ_F107, REQ_F108 |
| 2. Temperature Record Intake | UC004 | Import Temperature Records | Operator | 5 (Highest) | TC004.1, TC004.2, TC004.3 | REQ_F201, REQ_F202, REQ_F203 |
| 2. Temperature Record Intake | UC005 | Sync Google Sheet | Operator | 4 (High) | TC005.1, TC005.2 | REQ_F204, REQ_F202, REQ_F203 |
| 2. Temperature Record Intake | UC006 | Generate Record Fingerprint | System (included in UC004, UC005, UC007, UC016, UC018 and UC019) | 5 (Highest) | TC006.1, TC006.2 | REQ_F205 |
| 2. Temperature Record Intake | UC007 | Add Correction Record | Operator | 4 (High) | TC007.1, TC007.2 | REQ_F206, REQ_F207 |
| 3. Daily Sealing | UC008 | Seal Daily Records | Scheduler | 5 (Highest) | TC008.1, TC008.2, TC008.3 | REQ_F301, REQ_F302, REQ_F303, REQ_F304 |
| 3. Daily Sealing | UC009 | View Seal History | Company Admin, QA Officer | 1 (Lowest) | TC009.1, TC009.2 | REQ_F305 |
| 4. Public Verification | UC010 | Verify Record | Auditor / Inspector | 5 (Highest) | TC010.1, TC010.2, TC010.3 | REQ_F401, REQ_F402, REQ_F406 |
| 4. Public Verification | UC011 | Verify Shipment by QR Code | Receiver, Auditor / Inspector | 5 (Highest) | TC011.1, TC011.2 | REQ_F403, REQ_F404, REQ_F406 |
| 4. Public Verification | UC012 | Download Integrity Certificate | Auditor / Inspector, Receiver | 2 (Low) | TC012.1, TC012.2 | REQ_F405 |
| 5. Temperature Rules and Excursions | UC013 | Set Temperature Rule | Company Admin | 4 (High) | TC013.1, TC013.2 | REQ_F501, REQ_F502 |
| 5. Temperature Rules and Excursions | UC014 | Detect Temperature Excursion | System (included in UC004 and UC005) | 5 (Highest) | TC014.1, TC014.2 | REQ_F503, REQ_F504 |
| 5. Temperature Rules and Excursions | UC015 | Investigate Excursion Case | QA Officer | 3 (Medium) | TC015.1, TC015.2 | REQ_F505 |
| 5. Temperature Rules and Excursions | UC016 | Record Corrective Action | QA Officer | 3 (Medium) | TC016.1, TC016.2 | REQ_F506, REQ_F205 |
| 6. Shipment and Chain of Custody | UC017 | Create Shipment | Operator | 3 (Medium) | TC017.1, TC017.2 | REQ_F601, REQ_F403 |
| 6. Shipment and Chain of Custody | UC018 | Record Custody Handover | Operator | 3 (Medium) | TC018.1, TC018.2 | REQ_F602, REQ_F603, REQ_F205 |
| 6. Shipment and Chain of Custody | UC019 | Confirm Delivery | Receiver | 3 (Medium) | TC019.1, TC019.2 | REQ_F604, REQ_F205 |
| 6. Shipment and Chain of Custody | UC020 | View Shared Shipments | Receiver | 1 (Lowest) | TC020.1, TC020.2 | REQ_F605 |
| 7. Alerts, Dashboard and Reports | UC021 | Send Email Alert | System | 3 (Medium) | TC021.1, TC021.2 | REQ_F701 |
| 7. Alerts, Dashboard and Reports | UC022 | View Operator Dashboard | Operator | 1 (Lowest) | TC022.1, TC022.2 | REQ_F702 |
| 7. Alerts, Dashboard and Reports | UC023 | Generate GDP Compliance Report | QA Officer | 4 (High) | TC023.1, TC023.2 | REQ_F703 |

## Relationships
- Generalization: Company Admin, Operator, QA Officer and Receiver are kinds of Registered User (inherit Login, UC002).
- «include»: UC004, UC005, UC007, UC016, UC018, UC019 include UC006 (Generate Record Fingerprint); UC004 and UC005 include UC014 (Detect Temperature Excursion); UC011 includes UC010.
- «extend»: UC012 extends UC010 and UC011; UC021 extends UC014.
- Secondary actor Ethereum Sepolia (smart contract) is linked to UC008 and UC010; the Scheduler triggers UC008.

## Functional requirements
- **REQ_F101**: The system shall allow a company admin to register a company with the company name, SSM registration number, company type, business address and admin details.
- **REQ_F102**: The system shall activate a new company account only after the admin email is verified through a link that is valid for 24 hours.
- **REQ_F103**: The system shall reject a registration that uses an SSM registration number or email that is already registered, and shall enforce the password policy.
- **REQ_F104**: The system shall authenticate registered users by email and password and open the page for their role.
- **REQ_F105**: The system shall lock an account for 15 minutes after 5 failed login attempts in a row and shall block deactivated accounts.
- **REQ_F106**: The system shall let a user reset a forgotten password through an emailed link that is valid for 30 minutes.
- **REQ_F107**: The system shall allow a company admin to create, edit and deactivate user accounts with one of four roles: Company Admin, Operator, QA Officer and Receiver.
- **REQ_F108**: The system shall keep at least one active company admin for every company.
- **REQ_F201**: The system shall allow an operator to import temperature records from CSV (.csv) and Excel (.xlsx) files of up to 20 MB.
- **REQ_F202**: The system shall validate the required columns and values of imported data and list every rejected row with its reason.
- **REQ_F203**: The system shall not save the same reading twice (same logger ID and timestamp).
- **REQ_F204**: The system shall allow an operator to link a Google Sheet, map its columns and sync new rows manually or every hour.
- **REQ_F205**: The system shall give every new record a salted SHA-256 fingerprint when it is saved.
- **REQ_F206**: The system shall not allow any user to edit or delete an original record after it is saved.
- **REQ_F207**: The system shall allow an operator to add a correction record, with a mandatory reason, linked to the original record.
- **REQ_F301**: The system shall seal all records saved each day into one Merkle root at the scheduled time (00:05 Malaysia time by default).
- **REQ_F302**: The system shall store each daily Merkle root on the sealing smart contract on Ethereum Sepolia and save the transaction hash and each record's Merkle proof.
- **REQ_F303**: The system shall retry a failed seal up to 3 times, alert the company admin if it still fails, and add the unsealed records to the next seal.
- **REQ_F304**: The smart contract shall accept a root only from the authorised sealer wallet and only once for each date.
- **REQ_F305**: The system shall show the company admin and QA officer the seal history with the date, record count, Merkle root, transaction link and status.
- **REQ_F401**: The system shall let anyone verify a record by its record ID on a public page without logging in or using a crypto wallet.
- **REQ_F402**: The system shall recompute a record's fingerprint, check its Merkle proof against the root stored on the blockchain and show Verified, Mismatch or Pending.
- **REQ_F403**: The system shall give each shipment a unique QR code and link that opens its public verification page.
- **REQ_F404**: The system shall verify all sealed records of a shipment and show a summary of the result.
- **REQ_F405**: The system shall generate a PDF certificate of data integrity only for a verified record or shipment.
- **REQ_F406**: The public verification page shall show only the record or shipment being verified and no other company data.
- **REQ_F501**: The system shall allow a company admin to set the minimum and maximum temperature of each product, between -80 °C and 40 °C.
- **REQ_F502**: The system shall keep every previous version of a temperature rule when the rule is changed.
- **REQ_F503**: The system shall check every new reading against its product's temperature rule and flag readings outside the range.
- **REQ_F504**: The system shall open an excursion case for flagged readings and group consecutive flagged readings from the same logger into one case.
- **REQ_F505**: The system shall allow a QA officer to investigate an excursion case and record the findings and root cause, or close it as a false alarm with a justification.
- **REQ_F506**: The system shall allow a QA officer to record the corrective action and stock decision and close the case.
- **REQ_F601**: The system shall allow an operator to create a shipment with the product, batch, quantity, origin, receiver and assigned logger.
- **REQ_F602**: The system shall record each custody handover with the parties, time, location and temperature at handover.
- **REQ_F603**: The system shall reject a handover whose time is not later than the previous handover of the same shipment.
- **REQ_F604**: The system shall allow a receiver to confirm or reject a delivery with the received quantity and condition.
- **REQ_F605**: The system shall show a receiver only the shipments shared with their own organisation.
- **REQ_F701**: The system shall email the company's active QA officers and admins when an excursion is detected, and show a dashboard warning if the email cannot be delivered.
- **REQ_F702**: The system shall show an operator dashboard with records imported today, records pending seal, last seal status, open excursion cases, active shipments and recent alerts.
- **REQ_F703**: The system shall generate a GDP compliance report as a PDF for a shipment or storage location, and mark it PROVISIONAL if any record is not sealed yet.

## Design values assumed in the draft (check against the real build)
- Daily seal at 00:05 Malaysia time for the previous day; retry 3 times, 10 minutes apart; one root per date, sealer wallet only.
- Import: .csv/.xlsx up to 20 MB; required columns logger_id, product_code, location, timestamp, temperature_c; duplicates = same logger and timestamp.
- Login: lock for 15 minutes after 5 failed attempts; reset link valid 30 minutes; verification link valid 24 hours; password at least 8 characters with a letter, number and symbol.
- Temperature rule range -80 °C to 40 °C; a reading equal to a limit is in range; email alert retries 3 times over 15 minutes.
- Test data: ColdLink Logistics Sdn Bhd, Klinik Sejahtera Setapak, products HBV-01/INS-01 (2.0 to 8.0 °C), LogTag TRIX-8 loggers, test dates in March 2027.

## Risk scheme
Total risk R = Likelihood (1 to 9) x Impact (1, 10, 50, 100, 500, 1000). Priority: R < 1000 = 1 (Lowest), < 3000 = 2 (Low), < 5000 = 3 (Medium), < 8000 = 4 (High), otherwise 5 (Highest). Exit criteria: 49 of 49 executed, at least 47 pass, all 25 priority 4 and 5 test cases pass.
