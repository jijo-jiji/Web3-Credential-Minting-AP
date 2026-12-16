# Web3 Immutable Data Anchoring & Verification API

This project is a decentralized application (dApp) backend built with Django REST Framework and Web3.py. It automates the process of verifying and anchoring high-value digital records (e.g., academic credentials, employment contracts, software licenses, or compliance certificates) onto the Ethereum Sepolia Testnet and synchronizes status updates back to a Google Sheet.

---

## 🎯 The Business Case: Universal Data Privacy & Compliance

Storing personal identifiable information (PII) like employee salaries, medical records, or student details directly on a public blockchain violently violates privacy frameworks like the PDPA and GDPR.

This architecture solves that by acting as a universal cryptographic bridge. It takes plain-text data from a Web2 source (e.g., Google Sheets, ERPs, or legacy databases), runs it through a SHA-256 one-way hashing algorithm, and only anchors the resulting 64-character digital fingerprint to the blockchain. Third parties can verify data mathematically without ever exposing the raw records on a public ledger.

---

## 🏗️ System Architecture

```mermaid
graph TD
    A[Web2 Database / Google Sheet] <-->|Read/Write via API| B(Sync Engine: sync_sheet.py)
    B -->|POST Record Info| C[Django Backend]
    C -->|Hash Data & Send Txn| D[Alchemy RPC Node]
    D -->|Anchor Hash| E[Sepolia Smart Contract]
    C -->|Return Txn Hash| B
```

- **Web2 Database (Google Sheets Demo)**: Serves as the administrative dashboard. The synchronizer script reads new entries and writes back transaction hashes once they are successfully anchored on-chain.
- **Django Backend**: Generates a SHA-256 hash of the target information, formats it for Solidity (`bytes32`), and signs/sends a transaction to anchor it.
- **Sepolia Smart Contract**: Stores valid hashes immutably on the Ethereum blockchain for decentralized verification. Contains logic to prevent duplicate record entries to save gas.

---

## 🚀 Setup & Installation

### 1. Prerequisites
- **Python 3.10+**
- A **Google Cloud Platform (GCP)** project with the Google Sheets and Google Drive APIs enabled.
- An **Alchemy** (or Infura) API Key for Ethereum Sepolia.
- A **Sepolia wallet** with test ETH.

### 2. Install Dependencies
Clone the repository and set up a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows use `venv\Scripts\activate`
pip install -r requirements.txt
```

### 3. Environment Configuration (`.env`)
Create a `.env` file in the root directory:
```env
# Web3 Configuration
ALCHEMY_RPC_URL="https://eth-sepolia.g.alchemy.com/v2/YOUR_API_KEY"
WALLET_PRIVATE_KEY="YOUR_WALLET_PRIVATE_KEY"
CONTRACT_ADDRESS="YOUR_SMART_CONTRACT_ADDRESS"

# Django Configuration
DJANGO_SECRET_KEY="your-secret-key"
DEBUG=True
```

### 4. Smart Contract ABI & Google Credentials
For security and code cleanliness, sensitive files and massive JSON arrays are kept out of the main logic:
- **`google_credentials.json`**: Place your GCP Service Account credential JSON file in the root directory. Ensure the target Google Sheet is shared with the `client_email` specified in this file (Editor permissions).
- **`abi.json`**: Create this file in your `credential_api` folder and paste the compiled Application Binary Interface (ABI) of your Solidity smart contract so Web3.py can interact with it.

---

## 📡 API Endpoints

### 1. Issue & Anchor Record
Hashes the payload data, signs it with the server wallet, and anchors it on the blockchain. *(Note: This demo is currently configured for an Academic Credential schema, but the underlying engine accepts any JSON structure).*

* **URL**: `/api/v1/issue/`
* **Method**: `POST`
* **Payload**:
  ```json
  {
    "name": "Azizi",
    "course": "Software Engineering",
    "graduation_date": "2026-10-01"
  }
  ```
* **Success Response (201 Created)**:
  ```json
  {
    "status": "success",
    "message": "Record successfully anchored to blockchain.",
    "document_hash": "dfba51eec2cbf7eafec61e535081287c022edf7ec353abd738efbe5b805b31a1",
    "transaction_hash": "0x07c118db7ad5...",
    "explorer_url": "https://sepolia.etherscan.io/tx/0x07c118db7ad5..."
  }
  ```

### 2. Verify Record
Queries the smart contract directly to verify if the given SHA-256 hash was officially issued. This is a read-only call (0 gas).

* **URL**: `/api/v1/verify/<document_hash>/`
* **Method**: `GET`
* **Success Response (200 OK)**:
  ```json
  {
    "status": "success",
    "message": "Record is valid and mathematically verified.",
    "document_hash": "dfba51eec2cbf7eafec61e535081287c022edf7ec353abd738efbe5b805b31a1",
    "anchored_timestamp": 1718686080
  }
  ```

---

## ⚙️ Usage (Demo Flow)

### Step 1: Start the Django Backend Server
```bash
python manage.py runserver
```

### Step 2: Run the Web2-to-Web3 Sync Script
To scan the spreadsheet for new un-anchored records, process them, and save the transaction hashes back to Google Sheets, run:
```bash
python sync_sheet.py
```

---

## 🖥️ Running the web app

This repo is also home to **Immutal**, our final year project: tamper-evident temperature records for Malaysian cold-chain companies. Its web app has two parts that run side by side: the Django backend in this folder (app `coldchain`) and the Next.js frontend in `frontend/`. It has the app shell, the operator dashboard (UC022) and record import from .csv and .xlsx files (UC004).

You need **Python 3.12 or newer** (Django 6.0 needs it) and **Node.js 20 or newer**. The commands below are for Windows PowerShell.

### 1. Start the backend

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

For local development, your `.env` file in this folder needs at least these lines (git ignores the file):

```env
DJANGO_SECRET_KEY="any-long-random-string"
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
# Only if the frontend runs somewhere other than http://localhost:3000 (the default with DEBUG on).
# Django refuses log in, log out and uploads from any other address. On a live server
# (DEBUG off) it's empty, so it must be set to the real frontend's address.
# CSRF_TRUSTED_ORIGINS=http://localhost:3001
# Optional: the block explorer's transaction URL (default: Sepolia Etherscan)
# EXPLORER_TX_URL=https://sepolia.etherscan.io/tx/
```

Then create the database, add the demo data and start the server:

```powershell
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

`seed_demo` creates the data for test cases TC022.1 and TC022.2 and prints the demo logins. It only runs when `DEBUG` is on, and it's safe to run again. With `--no-readings` it creates only the companies, logins and products, for a demo on real imported data.

### 2. Start the frontend

In a second terminal:

```powershell
cd frontend
npm install
copy .env.example .env.local
npm run dev
```

The frontend uses the Django API. To work on it without Django, set `NEXT_PUBLIC_USE_MOCK=true` in `frontend/.env.local` and restart `npm run dev`. `frontend/README.md` explains the mock test states.

### 3. Log in and open the dashboard

1. Open http://localhost:3000 and select **Log in**. Django's login page opens on the app's address. Log in as `coldlink.operator`, with the password that `seed_demo` printed.
2. You land on the dashboard. Open http://localhost:3000/dashboard?date=2027-03-02 to see 216 records imported, 216 pending seal, and a Confirmed seal on 01/03/2027.

Log in as `medichill.operator` to see a company with no data.

### 4. Import the Nepal demo file

The demo data is "Long-range freeze-preventive vaccine carriers in Nepal: thermal data" by Sibole, Diesburg and Kumar (Mendeley Data, DOI 10.17632/j277dvs69g.1, CC BY 4.0). Download one logger file, for example `1000820981DHADAO3LS Started 5-13-2018, Finished 5-23-2018.csv`, and convert it to the import columns (`logger_id`, `product_code`, `location`, `timestamp`, `temperature_c`):

```powershell
python manage.py convert_nepal_file "1000820981DHADAO3LS Started 5-13-2018, Finished 5-23-2018.csv"
```

It writes `... import.csv` next to the file (times in Nepal time, +05:45; use `--utc-offset +08:00` to keep the same clock times). On the **Import records** page, choose that file, check the preview, select Import and confirm. The dashboard's Records imported today and Records pending seal go up by the number of readings saved.

### Checks

```powershell
python manage.py test
python manage.py check
cd frontend
npm run build
```

### Web app endpoints

| Endpoint | Who can call it | What it returns |
|---|---|---|
| `GET /api/v1/dashboard/summary/?date=YYYY-MM-DD&product=CODE` | Operators | Their company's dashboard figures for a Malaysia date (UC022) |
| `GET /api/v1/products/` | Any role | Their company's products |
| `GET /api/v1/me/` | Any role | Their name, role and company |
| `POST /api/v1/records/imports/` (form field `file`) | Operators | Checks a .csv or .xlsx file of up to 20 MB and returns its first 10 rows (UC004) |
| `GET /api/v1/records/imports/<id>/` | Operators | An import's status, progress and counts |
| `DELETE /api/v1/records/imports/<id>/` | Operators | Removes an import that hasn't started |
| `POST /api/v1/records/imports/<id>/start/` | Operators | Starts saving the rows as readings, in the background |
| `GET /api/v1/records/imports/<id>/rejected-rows/?page=N` | Operators | The rejected rows with their reasons, 25 to a page |
| `GET /api/v1/records/imports/<id>/rejected-rows.csv` | Operators | Every rejected row with its reason, as a CSV file |

The import endpoints only reach the operator's own company's imports. The prototype endpoints described above (`/api/health/`, `/api/v1/issue/` and `/api/v1/verify/<hash>/`) work as before.

---

## 🛣️ Production Roadmap (Future Scope)

While this prototype uses a manual trigger for the synchronization script, a production-grade deployment for enterprise clients would implement:
- **Event-Driven Webhooks**: Replacing the polling script with direct Webhook triggers from CRMs, ERPs, or Google Apps Script.
- **Asynchronous Task Queues**: Using Celery/Redis to handle Web3 transactions in the background to prevent API blocking during Ethereum network congestion.
- **Key Management Systems (KMS)**: Migrating the `.env` private key to AWS KMS or HashiCorp Vault for enterprise-grade cryptographic security.