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
