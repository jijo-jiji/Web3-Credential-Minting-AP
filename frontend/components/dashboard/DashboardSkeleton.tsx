const LABELS = [
  "Records imported today",
  "Records pending seal",
  "Last seal",
  "Open excursion cases",
  "Active shipments",
  "Recent alerts",
];

/** Grey cards while the figures load. No numbers are shown until real ones arrive. */
export function DashboardSkeleton() {
  return (
    <div className="card-grid" aria-busy="true" aria-label="Loading the dashboard">
      {LABELS.map((label) => (
        <section className="card" key={label}>
          <div className="card-main">
            <div className="card-label">{label}</div>
            <div className="card-value">
              <span className="skeleton" aria-hidden="true">
                000
              </span>
            </div>
          </div>
        </section>
      ))}
    </div>
  );
}
