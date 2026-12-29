// Every call to the Django backend goes through this file. The app runs on real data; setting
// NEXT_PUBLIC_USE_MOCK=true swaps in the fake figures of lib/mock.ts, for working on the
// frontend without Django.

import { MOCK_PRODUCTS, mockDashboardSummary, type MockScenario } from "./mock";
import type {
  DashboardFilters,
  DashboardSummary,
  Product,
  RecordImport,
  RejectedRowsPage,
  Session,
  VerifyResult,
} from "./types";

export const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK === "true";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    /** Django's answer, such as {"file": ["Choose a .csv or .xlsx file."]}, if it sent one. */
    readonly body: unknown = null,
  ) {
    super(message);
  }
}

/**
 * The message Django gave for a form field, such as "file", or its general "detail"
 * message when no field is named. Null if the error has neither.
 */
export function errorMessage(error: unknown, field = "detail"): string | null {
  if (!(error instanceof ApiError) || typeof error.body !== "object" || error.body === null) return null;
  const value = (error.body as Record<string, unknown>)[field];
  if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  return typeof value === "string" ? value : null;
}

async function apiError(method: string, path: string, response: Response): Promise<ApiError> {
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // Not JSON, for example a proxy error page.
  }
  return new ApiError(`${method} ${path} failed with ${response.status}`, response.status, body);
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path, {
    // Sends the Django session cookie.
    credentials: "include",
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  if (!response.ok) throw await apiError("GET", path, response);
  return (await response.json()) as T;
}

/**
 * Django refuses a POST or DELETE made with the session cookie unless it also carries the
 * CSRF token from the csrftoken cookie, so that another website can't send one for the user.
 */
function csrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

async function send<T>(method: "POST" | "DELETE", path: string): Promise<T | null> {
  const response = await fetch(path, {
    method,
    credentials: "include",
    headers: { Accept: "application/json", "X-CSRFToken": csrfToken() },
    cache: "no-store",
  });
  if (!response.ok) throw await apiError(method, path, response);
  return response.status === 204 ? null : ((await response.json()) as T);
}

/**
 * Who is logged in to Django: GET /api/v1/me/ with the browser's own cookies.
 *
 * It runs on the server, once per page, so it calls Django directly at DJANGO_API_URL instead of
 * going through the /api/v1 proxy. Null when nobody is logged in, or when the account isn't
 * linked to a company yet. Throws ApiError when Django can't be reached or fails.
 */
export async function getSignedInUser(cookieHeader: string): Promise<Session | null> {
  // The same default address as the proxy in next.config.ts.
  const url = `${process.env.DJANGO_API_URL ?? "http://127.0.0.1:8000"}/api/v1/me/`;
  let response: Response;
  try {
    response = await fetch(url, {
      headers: { Accept: "application/json", Cookie: cookieHeader },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(`GET ${url} got no answer`, 0);
  }
  if (response.status === 401 || response.status === 403) return null;
  if (!response.ok) throw await apiError("GET", url, response);
  return (await response.json()) as Session;
}

const LOGIN = "/api-auth/login/";

/**
 * Logs in to Django with its own session login, which next.config.ts passes on (UC002). False
 * when the username or password is wrong. Throws ApiError when the login couldn't be checked, or
 * when the account isn't linked to a company yet: errorMessage() then has Django's explanation.
 */
export async function logIn(username: string, password: string): Promise<boolean> {
  // Django refuses a login without its CSRF token. Opening its login page sets the cookie.
  if (!csrfToken()) await fetch(LOGIN, { credentials: "include", cache: "no-store" });
  const response = await fetch(LOGIN, {
    method: "POST",
    credentials: "include",
    headers: { "X-CSRFToken": csrfToken() },
    body: new URLSearchParams({ username, password }),
    // Django answers a good login with a redirect and a bad one with its login page again, a
    // plain 200. "manual" lets us see the redirect instead of following it.
    redirect: "manual",
    cache: "no-store",
  });
  if (response.type !== "opaqueredirect") {
    if (response.ok) return false;
    throw await apiError("POST", LOGIN, response);
  }
  await getJson<Session>("/api/v1/me/");
  return true;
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

// ---------- Record import (UC004). It needs the real API: there is no mock. ----------

const IMPORTS = "/api/v1/records/imports/";

/**
 * Uploads a .csv or .xlsx file for checking (REQ_F201). The answer has its first 10 rows;
 * nothing is saved until startImport. Uses XMLHttpRequest rather than fetch, because only it
 * reports how much of a big file has been sent.
 */
export function uploadImportFile(file: File, onProgress?: (percent: number) => void): Promise<RecordImport> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", IMPORTS);
    request.withCredentials = true;
    request.responseType = "json";
    request.setRequestHeader("Accept", "application/json");
    request.setRequestHeader("X-CSRFToken", csrfToken());
    request.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) onProgress(Math.round((event.loaded / event.total) * 100));
    };
    request.onload = () => {
      if (request.status === 201) resolve(request.response as RecordImport);
      else reject(new ApiError(`POST ${IMPORTS} failed with ${request.status}`, request.status, request.response));
    };
    request.onerror = () => reject(new ApiError(`POST ${IMPORTS} got no answer`, 0));
    const form = new FormData();
    form.append("file", file);
    request.send(form);
  });
}

/** An import's status, progress and counts. Poll it while the import runs (REQ_NF02). */
export function getImport(id: number): Promise<RecordImport> {
  return getJson<RecordImport>(`${IMPORTS}${id}/`);
}

/** Starts saving the file's rows as readings, in the background. */
export async function startImport(id: number): Promise<RecordImport> {
  return (await send<RecordImport>("POST", `${IMPORTS}${id}/start/`)) as RecordImport;
}

/** Removes an import that hasn't started, with its uploaded file. */
export async function cancelImport(id: number): Promise<void> {
  await send("DELETE", `${IMPORTS}${id}/`);
}

/** One page of 25 rejected rows, each with its reason (REQ_F202). */
export function getRejectedRows(id: number, page: number): Promise<RejectedRowsPage> {
  return getJson<RejectedRowsPage>(`${IMPORTS}${id}/rejected-rows/?page=${page}`);
}

/** Where the browser downloads every rejected row as a CSV file. */
export function rejectedRowsCsvUrl(id: number): string {
  return `${IMPORTS}${id}/rejected-rows.csv`;
}

// ---------- Public record verification (UC010). No login, and no mock: it needs the chain. ----------

export type VerifyOutcome =
  | { kind: "result"; data: VerifyResult }
  | { kind: "not-found" | "unavailable" | "too-many"; message: string };

/**
 * Verifies one record by its ID (REQ_F401, REQ_F402). Every failure becomes a message for the
 * page; there is never a result without the server having checked the blockchain.
 */
export async function verifyRecord(recordId: string): Promise<VerifyOutcome> {
  const path = `/api/v1/verify/records/${encodeURIComponent(recordId)}/`;
  let response: Response;
  try {
    response = await fetch(path, { headers: { Accept: "application/json" }, cache: "no-store" });
  } catch {
    return { kind: "unavailable", message: "Verification is temporarily unavailable. Please try again later." };
  }
  if (response.ok) return { kind: "result", data: (await response.json()) as VerifyResult };
  if (response.status === 404) return { kind: "not-found", message: "Record not found. Please check the record ID." };
  if (response.status === 429) {
    // REQ_NF13
    return { kind: "too-many", message: "Too many checks from this connection. Please wait a minute and try again." };
  }
  return { kind: "unavailable", message: "Verification is temporarily unavailable. Please try again later." };
}
