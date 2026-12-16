// Every call to the Django backend goes through this file, so switching from fake
// data to the real API is one setting: NEXT_PUBLIC_USE_MOCK=false.

import { MOCK_PRODUCTS, mockDashboardSummary, type MockScenario } from "./mock";
import type { DashboardFilters, DashboardSummary, Product } from "./types";

export const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK !== "false";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path, {
    // Sends the Django session cookie once login is built.
    credentials: "include",
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  if (!response.ok) {
    throw new ApiError(`GET ${path} failed with ${response.status}`, response.status);
  }
  return (await response.json()) as T;
}

/** The six dashboard figures for one day, and optionally one product (REQ_F702). */
export async function getDashboardSummary(
  filters: DashboardFilters,
  mockScenario?: MockScenario,
): Promise<DashboardSummary> {
  if (USE_MOCK) return mockDashboardSummary(filters, mockScenario);

  const params = new URLSearchParams({ date: filters.date });
  if (filters.product) params.set("product", filters.product);
  return getJson<DashboardSummary>(`/api/v1/dashboard/summary/?${params}`);
}

/** The company's products, for the product filter. */
export async function getProducts(): Promise<Product[]> {
  if (USE_MOCK) return MOCK_PRODUCTS;
  return getJson<Product[]>("/api/v1/products/");
}
