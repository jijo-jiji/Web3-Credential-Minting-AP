# Immutal SRS v1.0 summary (December 2026)

Copied from the team's notes on 16 Dec 2026. The full SRS (Immutal_SRS_v1.0, 100 pages, IEEE
template) is kept with the FYP documents. It uses the same use case IDs (UC001 to UC023) and
functional requirement IDs (REQ_F101 to REQ_F703) as the STP; see `use-case-model.md`.

## Structure of the full SRS
- 1 Introduction (purpose, conventions, readers, scope from defence form v3, 15 references)
- 2 Overall description (prototype origin, architecture figure, user classes, environment, constraints, documentation, assumptions AS-1 to AS-6 and dependencies DE-1 to DE-6)
- 3 Interfaces (14 screens, software interfaces, sealing contract interface: sealDay / rootOf / DaySealed / grantRole, REST endpoint groups under /api/v1/)
- 4 Functional requirements by module with User and Technical priority (x/5), plus traceability table REQ -> UC -> SCN -> STP TC
- 5 Use case diagrams and 23 scenarios SCN-1 to SCN-23 (SCN-n = UC00n)
- 6 Non-functional requirements REQ_NF01 to REQ_NF14; 7 database, legal (PDPA, NPRA GDP), internationalisation, reuse
- Appendix A glossary; B entity table, ERD (15 entities), state diagrams (shipment, excursion case, daily seal); C TBD list

## Non-functional requirements
- **REQ_NF01 Response time** (U4/T3): The system shall show normal pages and lists within 3 seconds, the result of a single record verification within 5 seconds, a shipment verification of up to 1,000 records within 20 seconds and a GDP compliance report within 30 seconds, for 95% of requests under normal load.
- **REQ_NF02 Processing time** (U4/T3): The system shall finish importing a 20 MB file within 3 minutes, finish a Google Sheet sync of up to 5,000 new rows within 2 minutes, and send an excursion alert email within 5 minutes of the reading being saved.
- **REQ_NF03 Secure transport and password storage** (U5/T4): The system shall serve every page and API call over HTTPS (TLS 1.2 or later) and shall store passwords only as salted hashes made with a slow password-hashing algorithm (PBKDF2 or Argon2).
- **REQ_NF04 Role-based access and company data isolation** (U5/T5): The system shall check the user's role and company on every API request, so that a user can reach only the functions of their role and only the data of their own company or receiver organisation.
- **REQ_NF05 Protection of the sealer key** (U3/T5): The system shall keep the private key of the sealer wallet only in the protected environment configuration of the server, and never in the source code, the repository, the database, the logs or the browser.
- **REQ_NF06 Privacy of data on the blockchain** (U5/T5): The system shall write only the seal date and the daily Merkle root to the blockchain, and never a temperature reading, a record field or any personal data.
- **REQ_NF07 Audit log** (U4/T4): The system shall write an audit log entry, with the user, time and action, for every login, failed login, account or role change, temperature rule change, correction, excursion case decision and rejected attempt to edit or delete a record, and no user shall be able to change or delete audit log entries.
- **REQ_NF08 Sealing reliability** (U5/T5): The system shall include every saved record in exactly one confirmed seal, and under normal network conditions the daily seal shall be confirmed by 01:00 Malaysia time.
- **REQ_NF09 Availability** (U4/T3): The hosted deployment shall be available at least 99% of the time each month for the public verification page and the API, excluding planned maintenance announced to company admins at least 24 hours in advance.
- **REQ_NF10 Usability and responsive layout** (U4/T2): The system shall work on screens from 360 pixels (phone) to 1920 pixels wide, and the public verification page shall let a first-time user verify a record or a shipment without training.
- **REQ_NF11 Browser compatibility** (U3/T2): The system shall support the latest two versions of Google Chrome, Microsoft Edge, Mozilla Firefox and Safari (macOS and iOS), without any browser plug-in or crypto wallet.
- **REQ_NF12 Constant blockchain cost** (U4/T4): The system shall send at most one sealing transaction per day, so that the gas cost does not grow with the number of records or companies.
- **REQ_NF13 Protection of the public pages** (U3/T3): The system shall limit each IP address to 30 verification requests per minute on the public verification page and API, and shall use random tokens of at least 128 bits in shipment verification links.
- **REQ_NF14 Maintainability** (U2/T4): The source code shall be kept in the team's GitHub repository with automated unit tests for fingerprinting, Merkle tree building, proof checking and the smart contract, and the REST API shall be documented in the OpenAPI format.

## To be determined (Appendix C)
- TBD-1 hosting provider and production availability target
- TBD-2 SMTP email provider
- TBD-3 NPRA GDP record retention period
- TBD-4 real company's logger export format and review
- TBD-5 final response time targets
- TBD-6 public page rate limit
- TBD-7 PDF and QR libraries
- TBD-8 scheduler technology (Celery Beat with Redis, or cron)

## Design values introduced in the SRS (check against the real build)
- Response times: pages 3 s, record verification 5 s, shipment of up to 1,000 records 20 s, GDP report 30 s (95% of requests)
- Import of a 20 MB file within 3 min; sync of 5,000 rows within 2 min; alert email within 5 min; seal confirmed by 01:00 MYT
- Rate limit 30 verification requests per minute per IP; shipment link tokens of at least 128 bits; 99% monthly availability
- Each seal stores its contract address; fingerprinted record columns are not updatable at database level; daily backups kept 30 days
