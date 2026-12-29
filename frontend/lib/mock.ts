// Fake data for the dashboard in mock mode, with the test states of TC022.
// Used only in mock mode (NEXT_PUBLIC_USE_MOCK=true), to work on the frontend without Django.

import { addDays } from "./format";
import type { DashboardFilters, DashboardSummary, Product, RecentAlert } from "./types";

/** Test states, picked with ?mock= in the URL (mock mode only). */
export const MOCK_SCENARIOS = ["normal", "empty", "error", "warnings"] as const;
export type MockScenario = (typeof MOCK_SCENARIOS)[number];

export function isMockScenario(value: string | null): value is MockScenario {
  return !!value && (MOCK_SCENARIOS as readonly string[]).includes(value);
}

/** Products from the STP test data (both 2.0 to 8.0 °C). */
export const MOCK_PRODUCTS: Product[] = [
  { code: "HBV-01", name: "Hepatitis B vaccine" },
  { code: "INS-01", name: "Insulin" },
];

/**
 * Figures from STP test case TC022.1: the operator has imported 216 records (all
 * pending seal), the last seal is the day before (Confirmed), and there are 2 open
 * excursion cases and 3 active shipments. Split by product so the product filter
 * changes the figures, as step 3 of TC022.1 expects.
 */
const FIGURES: Record<string, { imported: number; openCases: number; shipments: number }> = {
  "HBV-01": { imported: 144, openCases: 1, shipments: 2 },
  "INS-01": { imported: 72, openCases: 1, shipments: 1 },
};

/** Fake transaction hash: Etherscan opens but finds nothing. Real seals replace it. */
const FAKE_TX_URL = `https://sepolia.etherscan.io/tx/0x${"0".repeat(63)}1`;

function alertsFor(date: string): RecentAlert[] {
  return [
    {
      case_id: "EXC-2027-0012",
      product_code: "INS-01",
      temperature_c: 9.4,
      location: "Cold Room A",
      sent_at: `${date}T09:42:00+08:00`,
      delivered: true,
    },
    {
      case_id: "EXC-2027-0011",
      product_code: "HBV-01",
      temperature_c: 8.6,
      location: "Delivery truck 2",
      sent_at: `${date}T07:15:00+08:00`,
      delivered: true,
    },
  ];
}

export async function mockDashboardSummary(
  filters: DashboardFilters,
  scenario: MockScenario = "normal",
): Promise<DashboardSummary> {
  // Wait a little, like a real network call, so the loading state shows.
  await new Promise((resolve) => setTimeout(resolve, 400));

  if (scenario === "error") {
    throw new Error("Mock error: the dashboard API is not answering");
  }

  if (scenario === "empty") {
    return {
      date: filters.date,
      product: filters.product,
      records_imported_today: 0,
      records_pending_seal: 0,
      last_seal: null,
      open_excursion_cases: 0,
      active_shipments: 0,
      recent_alerts: [],
      warnings: { alert_not_delivered: false, readings_without_rule: 0 },
    };
  }

  const codes = filters.product ? [filters.product] : Object.keys(FIGURES);
  const rows = codes.map((code) => FIGURES[code]).filter(Boolean);
  const sum = (key: "imported" | "openCases" | "shipments") =>
    rows.reduce((total, row) => total + row[key], 0);

  const imported = sum("imported");
  let alerts = alertsFor(filters.date).filter(
    (alert) => !filters.product || alert.product_code === filters.product,
  );
  if (scenario === "warnings") {
    alerts = alerts.map((alert, i) => (i === 0 ? { ...alert, delivered: false } : alert));
  }

  return {
    date: filters.date,
    product: filters.product,
    records_imported_today: imported,
    // Today's records are sealed tonight at 00:05, so all of them are still pending.
    records_pending_seal: imported,
    last_seal: {
      date: addDays(filters.date, -1),
      status: "Confirmed",
      record_count: 228,
      tx_url: FAKE_TX_URL,
    },
    open_excursion_cases: sum("openCases"),
    active_shipments: sum("shipments"),
    recent_alerts: alerts,
    warnings: {
      alert_not_delivered: scenario === "warnings",
      readings_without_rule: scenario === "warnings" ? 12 : 0,
    },
  };
}
