"use client";

import { MOCK_SCENARIOS, type MockScenario } from "@/lib/mock";
import type { Product } from "@/lib/types";

export type FilterKey = "date" | "product" | "mock";

interface DashboardFiltersProps {
  date: string;
  product: string;
  products: Product[];
  /** The current test state, or null to hide the picker (real data). */
  scenario: MockScenario | null;
  onChange: (key: FilterKey, value: string) => void;
}

const SCENARIO_LABELS: Record<MockScenario, string> = {
  normal: "Normal (TC022.1)",
  empty: "No data yet (TC022.2)",
  error: "Loading error (TC022.2)",
  warnings: "With warnings",
};

export function DashboardFilters({ date, product, products, scenario, onChange }: DashboardFiltersProps) {
  return (
    <div className="filters">
      <label className="field">
        Date
        <input
          type="date"
          value={date}
          onChange={(event) => {
            if (event.target.value) onChange("date", event.target.value);
          }}
        />
      </label>

      <label className="field">
        Product
        <select value={product} onChange={(event) => onChange("product", event.target.value)}>
          <option value="">All products</option>
          {products.map((p) => (
            <option key={p.code} value={p.code}>
              {p.code} · {p.name}
            </option>
          ))}
        </select>
      </label>

      {scenario ? (
        <label className="field field-test">
          Test state (mock only)
          <select value={scenario} onChange={(event) => onChange("mock", event.target.value)}>
            {MOCK_SCENARIOS.map((s) => (
              <option key={s} value={s}>
                {SCENARIO_LABELS[s]}
              </option>
            ))}
          </select>
        </label>
      ) : null}
    </div>
  );
}
