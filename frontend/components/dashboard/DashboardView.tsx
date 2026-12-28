"use client";

// Operator dashboard, UC022 / REQ_F702. Test cases: TC022.1 and TC022.2 in the STP.
// The filters live in the URL (?date=&product=), so a filtered view can be shared or
// reloaded, and the tester can type the exact inputs the test cases use.

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Banner } from "@/components/Banner";
import { StatCard } from "@/components/StatCard";
import { StatusBadge } from "@/components/StatusBadge";
import { DashboardFilters, type FilterKey } from "@/components/dashboard/DashboardFilters";
import { DashboardSkeleton } from "@/components/dashboard/DashboardSkeleton";
import { getDashboardSummary, getProducts, USE_MOCK } from "@/lib/api";
import {
  formatCount,
  formatDate,
  formatDateTime,
  formatLongDate,
  formatTemperature,
  isIsoDate,
  todayInMalaysia,
} from "@/lib/format";
import { isMockScenario, type MockScenario } from "@/lib/mock";
import { canAccess } from "@/lib/nav";
import type { DashboardSummary, Product, Role } from "@/lib/types";

type LoadState =
  | { status: "loading" }
  | { status: "error" }
  | { status: "ready"; data: DashboardSummary };

/** `role` is null when the page couldn't check who is logged in (the server can't be reached). */
export function DashboardView({ role }: { role: Role | null }) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();

  const today = todayInMalaysia();
  const dateParam = params.get("date");
  const date = isIsoDate(dateParam) ? dateParam : today;
  const product = params.get("product") ?? "";
  const mockParam = params.get("mock");
  const scenario: MockScenario = isMockScenario(mockParam) ? mockParam : "normal";

  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [products, setProducts] = useState<Product[]>([]);
  const [attempt, setAttempt] = useState(0);

  // Load the products again on Retry too: if the API was down, the first load found none.
  useEffect(() => {
    getProducts()
      .then(setProducts)
      .catch(() => setProducts([]));
  }, [attempt]);

  useEffect(() => {
    let cancelled = false;
    setState({ status: "loading" });
    getDashboardSummary({ date, product: product || null }, scenario)
      .then((data) => {
        if (!cancelled) setState({ status: "ready", data });
      })
      .catch(() => {
        // TC022.2: show the error and no figures, never old or partial ones.
        if (!cancelled) setState({ status: "error" });
      });
    return () => {
      cancelled = true;
    };
  }, [date, product, scenario, attempt]);

  const setFilter = useCallback(
    (key: FilterKey, value: string) => {
      const next = new URLSearchParams(params.toString());
      const isDefault =
        value === "" || (key === "mock" && value === "normal") || (key === "date" && value === today);
      if (isDefault) next.delete(key);
      else next.set(key, value);
      const query = next.toString();
      router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
    },
    [params, pathname, router, today],
  );

  return (
    <>
      {/* The day in words, because the date field below follows the browser's language: in an English
          (US) browser it shows 2 March as 03/02. */}
      <p className="page-day">
        {date === today ? "Today, " : ""}
        {formatLongDate(date)}
      </p>

      <DashboardFilters
        date={date}
        product={product}
        products={products}
        scenario={USE_MOCK ? scenario : null}
        onChange={setFilter}
      />

      {state.status === "loading" ? <DashboardSkeleton /> : null}

      {state.status === "error" ? (
        <div className="error-box" role="alert">
          <p className="error-title">Dashboard data could not be loaded.</p>
          <button
            type="button"
            className="button button-primary"
            // Without a role the page couldn't check the account either, so reload all of it.
            onClick={() => (role === null ? window.location.reload() : setAttempt((n) => n + 1))}
          >
            Retry
          </button>
        </div>
      ) : null}

      {state.status === "ready" ? <DashboardCards data={state.data} role={role} today={today} /> : null}
    </>
  );
}

function DashboardCards({ data, role, today }: { data: DashboardSummary; role: Role | null; today: string }) {
  // A card links to its list only if the user's role can open that list.
  const linkIf = (path: string) => (role !== null && canAccess(role, path) ? path : undefined);
  const productQuery = data.product ? `&product=${encodeURIComponent(data.product)}` : "";
  const seal = data.last_seal;
  const alerts = data.recent_alerts.slice(0, 3);

  const isEmpty =
    data.records_imported_today === 0 &&
    data.records_pending_seal === 0 &&
    seal === null &&
    data.open_excursion_cases === 0 &&
    data.active_shipments === 0 &&
    data.recent_alerts.length === 0;

  return (
    <>
      {data.warnings.alert_not_delivered ? (
        <Banner tone="danger">
          <strong>Alert not delivered.</strong> An excursion alert email still failed after 3 tries, so
          the QA officers may not know about the case yet. Tell them directly.
        </Banner>
      ) : null}

      {data.warnings.readings_without_rule > 0 ? (
        <Banner tone="warning">
          <strong>{formatCount(data.warnings.readings_without_rule)} readings have no temperature rule.</strong>{" "}
          They were saved as &quot;No rule set&quot; and were not checked for excursions. Ask your company
          admin to set the rule.
        </Banner>
      ) : null}

      {isEmpty ? (
        <div className="guide">
          Import your first file to get started.{" "}
          {linkIf("/import") ? <Link href="/import">Import records</Link> : null}
        </div>
      ) : null}

      <div className="card-grid">
        <StatCard
          label={data.date === today ? "Records imported today" : `Records imported on ${formatDate(data.date)}`}
          value={formatCount(data.records_imported_today)}
          href={linkIf(`/records?imported=${data.date}${productQuery}`)}
        />

        <StatCard
          label="Records pending seal"
          value={formatCount(data.records_pending_seal)}
          href={linkIf(`/records?status=pending_seal${productQuery}`)}
          caption={
            data.records_pending_seal > 0 ? (
              <>
                <StatusBadge status="Pending Seal" />
                {data.date === today ? " Sealed tonight at 00:05" : null}
              </>
            ) : undefined
          }
        />

        <StatCard
          label="Last seal"
          value={seal ? formatDate(seal.date) : "0"}
          href={linkIf("/seals")}
          caption={
            seal ? (
              <>
                <StatusBadge status={seal.status} /> {formatCount(seal.record_count)} records
                {/* REQ_F303: they stay pending, so nothing is lost. */}
                {seal.status === "Failed" ? " not sealed. They go into the next seal." : null}
              </>
            ) : (
              "No seals yet"
            )
          }
          footer={
            seal?.tx_url ? (
              <a href={seal.tx_url} target="_blank" rel="noopener noreferrer">
                View transaction on Etherscan ↗
              </a>
            ) : undefined
          }
        />

        <StatCard
          label="Open excursion cases"
          value={formatCount(data.open_excursion_cases)}
          href={linkIf(`/excursions?status=open${productQuery}`)}
        />

        <StatCard
          label="Active shipments"
          value={formatCount(data.active_shipments)}
          href={linkIf(`/shipments?status=active${productQuery}`)}
        />

        <StatCard
          label="Recent alerts"
          value={formatCount(data.recent_alerts.length)}
          href={linkIf("/excursions")}
          caption={alerts.length === 0 ? "No recent alerts" : undefined}
          footer={
            alerts.length > 0 ? (
              <ul className="alert-list">
                {alerts.map((alert) => {
                  const caseHref = linkIf(`/excursions/${alert.case_id}`);
                  return (
                    <li key={alert.case_id}>
                      {caseHref ? (
                        <Link href={caseHref} className="mono">
                          {alert.case_id}
                        </Link>
                      ) : (
                        <span className="mono">{alert.case_id}</span>
                      )}{" "}
                      {alert.product_code}, {formatTemperature(alert.temperature_c)}, {alert.location}
                      <span className="muted"> · {formatDateTime(alert.sent_at)}</span>
                      {alert.delivered ? null : (
                        <>
                          {" "}
                          <StatusBadge status="Not delivered" />
                        </>
                      )}
                    </li>
                  );
                })}
              </ul>
            ) : undefined
          }
        />
      </div>
    </>
  );
}
