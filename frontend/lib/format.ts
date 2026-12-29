// Display rules from the SRS (section 3.1): dates as DD/MM/YYYY HH:mm in Malaysia time,
// temperatures in °C with one decimal place.

const MALAYSIA = "Asia/Kuala_Lumpur";

/** Today's date in Malaysia time, as YYYY-MM-DD. */
export function todayInMalaysia(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: MALAYSIA,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(now);
}

/** "2027-03-01" becomes "01/03/2027". */
export function formatDate(isoDate: string): string {
  const [year, month, day] = isoDate.split("-");
  return `${day}/${month}/${year}`;
}

/** "2027-03-02" becomes "Tuesday". */
export function formatWeekday(isoDate: string): string {
  return datePart(isoDate, { weekday: "long" });
}

/** "2027-03-02" becomes "Tuesday 2 March 2027", which can't be misread as 3 February. */
export function formatLongDate(isoDate: string): string {
  // Put together by hand: whether "Tuesday" gets a comma differs between browser versions.
  const day = datePart(isoDate, { day: "numeric" });
  const month = datePart(isoDate, { month: "long" });
  return `${formatWeekday(isoDate)} ${day} ${month} ${isoDate.slice(0, 4)}`;
}

function datePart(isoDate: string, part: Intl.DateTimeFormatOptions): string {
  return new Intl.DateTimeFormat("en-GB", { ...part, timeZone: "UTC" }).format(new Date(`${isoDate}T00:00:00Z`));
}

/** An ISO timestamp becomes "02/03/2027 09:42" in Malaysia time. */
export function formatDateTime(iso: string): string {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: MALAYSIA,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(iso));
  const part = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((p) => p.type === type)?.value ?? "";
  return `${part("day")}/${part("month")}/${part("year")} ${part("hour")}:${part("minute")}`;
}

/** 8.6 becomes "8.6 °C". */
export function formatTemperature(celsius: number): string {
  return `${celsius.toFixed(1)} °C`;
}

/** 1216 becomes "1,216". */
export function formatCount(n: number): string {
  return new Intl.NumberFormat("en-MY").format(n);
}

/** Adds (or with a negative number, takes away) days from a YYYY-MM-DD date. */
export function addDays(isoDate: string, days: number): string {
  const d = new Date(`${isoDate}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** True for a real date written as YYYY-MM-DD. */
export function isIsoDate(value: string | null): value is string {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const d = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === value;
}

/** 56635 becomes "55.3 KB", and 20971520 becomes "20.0 MB". */
export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} bytes`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
