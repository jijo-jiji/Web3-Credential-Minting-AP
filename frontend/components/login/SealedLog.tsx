import { StatusBadge } from "@/components/StatusBadge";
import { addDays, formatWeekday, todayInMalaysia } from "@/lib/format";

/**
 * Made-up readings in °C, one every 90 minutes: two whole days, then today so far. Yesterday goes
 * above 8 °C, because what matters is that a reading like that stays in the log.
 */
const DAYS = [
  [4.3, 4.1, 4.4, 4.2, 4.6, 4.9, 5.4, 5.8, 5.6, 5.9, 5.3, 5.0, 4.7, 4.8, 4.5, 4.4],
  [4.2, 4.4, 4.3, 4.6, 4.8, 5.3, 6.9, 9.6, 8.7, 6.8, 5.7, 5.2, 4.9, 4.6, 4.7, 4.4],
  [4.5, 4.2, 4.3, 4.1, 4.5, 4.8, 5.2, 5.5, 5.3],
];
const READINGS_PER_DAY = 16;

// The chart runs from 0 to 12 °C. Places in it are percentages, so it can stretch to any width.
const HIGHEST = 12;
const MAX = 8;
const MIN = 2;

const xOf = (day: number, reading: number) => ((day + (reading + 0.5) / READINGS_PER_DAY) / DAYS.length) * 100;
const yOf = (celsius: number) => (1 - celsius / HIGHEST) * 100;

const POINTS = DAYS.flatMap((readings, day) =>
  readings.map((celsius, reading) => ({ celsius, x: xOf(day, reading), y: yOf(celsius) })),
);
const PEAK = POINTS.reduce((highest, point) => (point.celsius > highest.celsius ? point : highest));

/**
 * What Immutal does, beside the login form: the temperature log of immutal.xyz, with the badges
 * the app uses for sealed and pending records. The readings are made up, and the chart says so:
 * nobody is logged in here, so it must not look like a company's data. The limits are part of the
 * text on purpose, so the page never claims more than a seal does.
 */
export function SealedLog() {
  const today = todayInMalaysia();

  return (
    <aside className="login-about" aria-label="How Immutal works">
      <p className="login-statement">Each day&apos;s readings are sealed, so any later change can be detected.</p>

      <div
        className="log-sheet"
        role="img"
        aria-label={`Example temperature log. The past two days are sealed, including a rise to ${PEAK.celsius} °C, above the ${MAX} °C limit. Today is pending seal.`}
      >
        <div className="log-chart">
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            <rect className="log-range" x="0" y={yOf(MAX)} width="100" height={yOf(MIN) - yOf(MAX)} />
            <path className="log-limit" d={`M0 ${yOf(MAX)}H100M0 ${yOf(MIN)}H100`} />
            <path className="log-midnight" d={DAYS.map((_, day) => `M${xOf(day, -0.5)} 0V100`).slice(1).join("")} />
            <path className="log-line" d={`M${POINTS.map((p) => `${p.x.toFixed(2)} ${p.y.toFixed(2)}`).join("L")}`} />
          </svg>
          <span className="log-example">Example</span>
          <span className="log-label" style={{ top: `${yOf(MAX)}%` }}>
            {MAX} °C
          </span>
          <span className="log-label" style={{ top: `${yOf(MIN)}%` }}>
            {MIN} °C
          </span>
          <span className="log-peak" style={{ left: `${PEAK.x}%`, top: `${PEAK.y}%` }}>
            {PEAK.celsius} °C
          </span>
        </div>
        {DAYS.map((_, day) => {
          const daysAgo = DAYS.length - 1 - day;
          return (
            <div className="log-day" key={day}>
              <span>{daysAgo === 0 ? "Today" : formatWeekday(addDays(today, -daysAgo))}</span>
              <StatusBadge status={daysAgo === 0 ? "Pending Seal" : "Sealed"} />
            </div>
          );
        })}
      </div>

      <p className="muted">
        A seal can&apos;t prove that a sensor measured correctly, or reveal a change made before the day was
        sealed.
      </p>
    </aside>
  );
}
