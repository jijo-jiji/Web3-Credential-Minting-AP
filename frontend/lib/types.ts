export type Role = "company_admin" | "operator" | "qa_officer" | "receiver";

export interface Session {
  name: string;
  role: Role;
  company: string;
}

export interface NavItem {
  href: string;
  label: string;
}

export interface Product {
  code: string;
  name: string;
}

/** Status of a daily seal, from the seal state diagram in the SRS (Appendix B). */
export type SealStatus = "Pending" | "Confirmed" | "Failed" | "No records";

export interface LastSeal {
  /** The day that was sealed, YYYY-MM-DD in Malaysia time. */
  date: string;
  status: SealStatus;
  record_count: number;
  /** Sepolia Etherscan link to the sealing transaction, null until it is sent. */
  tx_url: string | null;
}

export interface RecentAlert {
  case_id: string;
  product_code: string;
  temperature_c: number;
  location: string;
  /** When the alert was raised, ISO 8601 with its offset. */
  sent_at: string;
  /** False when the email could not be delivered (REQ_F701). */
  delivered: boolean;
}

/** Response of GET /api/v1/dashboard/summary/?date=YYYY-MM-DD&product=CODE (REQ_F702). */
export interface DashboardSummary {
  date: string;
  product: string | null;
  records_imported_today: number;
  records_pending_seal: number;
  last_seal: LastSeal | null;
  open_excursion_cases: number;
  active_shipments: number;
  recent_alerts: RecentAlert[];
  warnings: {
    /** An excursion alert email still failed after all retries (REQ_F701). */
    alert_not_delivered: boolean;
    /** Readings saved as "No rule set" because their product has no rule (REQ_F503). */
    readings_without_rule: number;
  };
}

export interface DashboardFilters {
  /** YYYY-MM-DD in Malaysia time. */
  date: string;
  /** Product code, or null for all products. */
  product: string | null;
}

/** Status of a record import (UC004): Ready (checked, not started), Importing, then Done or Failed. */
export type ImportStatus = "Ready" | "Importing" | "Done" | "Failed";

/** The columns every import file needs (REQ_F202), in the order the import page shows them. */
export const IMPORT_COLUMNS = ["logger_id", "product_code", "location", "timestamp", "temperature_c"] as const;
export type ImportColumn = (typeof IMPORT_COLUMNS)[number];

export interface ImportPreviewRow {
  /** The row's number in the spreadsheet: the column names are row 1. */
  row: number;
  /** The five values as text, as in the file. */
  values: Record<ImportColumn, string>;
  /** Why the row would be rejected, or "" if it's fine. */
  problem: string;
}

/** Response of the endpoints under /api/v1/records/imports/ (UC004). */
export interface RecordImport {
  id: number;
  file_name: string;
  /** In bytes. */
  file_size: number;
  status: ImportStatus;
  /** The name of the operator who uploaded the file. */
  uploaded_by: string;
  /** The file's other columns, which aren't imported. */
  ignored_columns: string[];
  /** The first 10 rows. */
  preview: ImportPreviewRow[];
  /** About how many rows the file has, or null if the file doesn't say. */
  rows_expected: number | null;
  rows_done: number;
  /** New readings saved, Pending Seal. */
  saved: number;
  /** Rows skipped because the reading was already saved (REQ_F203). */
  duplicates: number;
  /** Rows not saved, each listed with its reason (REQ_F202). */
  rejected: number;
  /** Why the import failed, or "". */
  error: string;
  /** ISO 8601 with +08:00. */
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface RejectedRow {
  row: number;
  reason: string;
  values: Record<ImportColumn, string>;
}

/** Response of GET /api/v1/records/imports/<id>/rejected-rows/?page=N: 25 rows to a page. */
export interface RejectedRowsPage {
  count: number;
  page: number;
  page_size: number;
  results: RejectedRow[];
}

// ---------- Public record verification (UC010) ----------

/** GET /api/v1/verify/records/<record ID>/: the record asked for, and nothing else (REQ_F406). */
export interface VerifyResult {
  result: "VERIFIED" | "MISMATCH" | "PENDING";
  /** The banner sentence, exactly as SCN-10 words it. */
  message: string;
  record: {
    id: string;
    type: string;
    company: string;
    logger: string | null;
    product: string | null;
    location: string;
    recorded_at: string;
    temperature_c: number | null;
    fingerprint: string;
  };
  /** Null while the record is pending. */
  seal: {
    date: string;
    merkle_root: string;
    contract_address: string;
    tx_hash: string;
    tx_url: string | null;
  } | null;
  certificate_available: boolean;
}
