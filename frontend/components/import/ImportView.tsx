"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useId, useState } from "react";
import { Banner } from "@/components/Banner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { StatusBadge } from "@/components/StatusBadge";
import {
  ApiError,
  USE_MOCK,
  cancelImport,
  errorMessage,
  getImport,
  getRejectedRows,
  rejectedRowsCsvUrl,
  startImport,
  uploadImportFile,
} from "@/lib/api";
import { formatCount, formatDateTime, formatFileSize } from "@/lib/format";
import { IMPORT_COLUMNS, type RecordImport, type RejectedRowsPage } from "@/lib/types";
import { ImportTable } from "./ImportTable";

// REQ_F201: the same limit as coldchain/spreadsheets.py, checked here too so a big file isn't
// sent for nothing.
const MAX_FILE_SIZE = 20 * 1024 * 1024;
// REQ_NF02: how often the page asks for the progress of a running import.
const POLL_MS = 1000;

/**
 * UC004 in three steps: choose a file and see its first 10 rows, confirm the import and follow
 * its progress, then read the summary and the rejected rows. The import's id sits in the URL
 * (?id=12), so a reload or a shared link comes back to the same import.
 */
export function ImportView() {
  const router = useRouter();
  const pathname = usePathname();
  const idParam = useSearchParams().get("id");
  const importId = idParam && /^\d+$/.test(idParam) ? Number(idParam) : null;

  const [current, setCurrent] = useState<RecordImport | null>(null);
  const [systemError, setSystemError] = useState<string | null>(null);
  // Goes up when an import is started, so the effect below starts polling it.
  const [startedCount, setStartedCount] = useState(0);

  const showImport = useCallback(
    (id: number | null) => router.replace(id === null ? pathname : `${pathname}?id=${id}`),
    [router, pathname],
  );

  // Loads the import named in the URL, then keeps polling it while it runs.
  useEffect(() => {
    if (importId === null) {
      setCurrent(null);
      return;
    }
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const load = async () => {
      try {
        const answer = await getImport(importId);
        if (stopped) return;
        setCurrent(answer);
        setSystemError(null);
        if (answer.status === "Importing") timer = setTimeout(load, POLL_MS);
      } catch (error) {
        if (stopped) return;
        if (error instanceof ApiError && error.status === 404) {
          setSystemError("That import doesn't exist, or belongs to another company.");
          setCurrent(null);
        } else {
          setSystemError("Couldn't reach the server to check the import. Trying again…");
          timer = setTimeout(load, POLL_MS * 5);
        }
      }
    };
    load();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [importId, startedCount]);

  if (USE_MOCK) {
    return (
      <Banner tone="warning">
        Importing needs the real API. Set NEXT_PUBLIC_USE_MOCK=false in frontend/.env.local and restart
        the frontend.
      </Banner>
    );
  }

  return (
    <>
      <Steps record={importId === null ? null : current} />
      {systemError ? <Banner tone="danger">{systemError}</Banner> : null}
      {importId === null ? (
        <ChooseFile onChecked={(answer) => showImport(answer.id)} onSystemError={setSystemError} />
      ) : current === null || current.id !== importId ? (
        systemError ? (
          <button type="button" className="button" onClick={() => showImport(null)}>
            Choose a file
          </button>
        ) : (
          <p className="muted">Loading the import…</p>
        )
      ) : current.status === "Ready" ? (
        <Preview
          record={current}
          onStarted={(answer) => {
            setCurrent(answer);
            setStartedCount((count) => count + 1);
          }}
          onCancelled={() => showImport(null)}
          onSystemError={setSystemError}
        />
      ) : (
        <Progress record={current} onAnother={() => showImport(null)} />
      )}
    </>
  );
}

// ---------- The three steps, above every one of them ----------

const STEPS = ["Choose a file", "Check the first rows", "Import"];

/** Which steps are behind the operator and which one they're on. `record` is null before a file is checked. */
function Steps({ record }: { record: RecordImport | null }) {
  const done = record === null ? 0 : record.status === "Ready" ? 1 : record.status === "Done" ? 3 : 2;
  return (
    <ol className="steps" aria-label="Steps of an import">
      {STEPS.map((step, index) => (
        <li
          key={step}
          className={index < done ? "step-done" : undefined}
          aria-current={index === done ? "step" : undefined}
        >
          <span>{step}</span>
        </li>
      ))}
    </ol>
  );
}

// ---------- Step 1: choose a file (REQ_F201) ----------

function ChooseFile({
  onChecked,
  onSystemError,
}: {
  onChecked: (answer: RecordImport) => void;
  onSystemError: (message: string | null) => void;
}) {
  const inputId = useId();
  const errorId = useId();
  const [file, setFile] = useState<File | null>(null);
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [sending, setSending] = useState<number | null>(null);

  const choose = (chosen: File | null) => {
    setFile(chosen);
    setFieldError(chosen ? fileProblem(chosen) : null);
  };

  const check = async () => {
    if (!file) {
      setFieldError("Choose a .csv or .xlsx file.");
      return;
    }
    const problem = fileProblem(file);
    if (problem) {
      setFieldError(problem);
      return;
    }
    onSystemError(null);
    setSending(0);
    try {
      onChecked(await uploadImportFile(file, setSending));
    } catch (error) {
      // A problem with the file goes next to the field; anything else in the top banner.
      const message = errorMessage(error, "file");
      const detail = errorMessage(error) ?? "";
      if (message) setFieldError(message);
      else if (detail.startsWith("CSRF"))
        // A setup problem, not the user's: see "Run it" in frontend/README.md.
        onSystemError("The server didn't accept the upload from this address (CSRF_TRUSTED_ORIGINS). Ask the administrator.");
      else if (error instanceof ApiError && error.status === 403)
        onSystemError("Your account can't import records for this company.");
      else onSystemError("The file couldn't be sent. Check your connection and try again.");
      setSending(null);
    }
  };

  return (
    <section className="panel">
      <h2>Choose a file</h2>
      <p className="muted">
        The first row must name these columns: {IMPORT_COLUMNS.map((c, i) => (
          <span key={c}>
            {i > 0 ? ", " : ""}
            <code>{c}</code>
          </span>
        ))}
        . Other columns are ignored. Times without a time zone are read as Malaysia time.
      </p>
      <div className="field">
        <label htmlFor={inputId}>File (.csv or .xlsx, up to 20 MB)</label>
        <input
          id={inputId}
          type="file"
          accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          aria-invalid={fieldError ? true : undefined}
          aria-describedby={fieldError ? errorId : undefined}
          disabled={sending !== null}
          onChange={(event) => choose(event.target.files?.[0] ?? null)}
        />
        {fieldError ? (
          <span id={errorId} className="field-error">
            {fieldError}
          </span>
        ) : null}
      </div>
      {sending !== null ? (
        <ProgressBar
          percent={sending}
          label={sending < 100 ? `Sending the file: ${sending}%` : "Checking the file…"}
        />
      ) : null}
      <div className="actions">
        <button type="button" className="button button-primary" onClick={check} disabled={sending !== null}>
          Check file
        </button>
      </div>
    </section>
  );
}

function fileProblem(file: File): string | null {
  if (!/\.(csv|xlsx)$/i.test(file.name)) return "Choose a .csv or .xlsx file.";
  if (file.size === 0) return "This file is empty.";
  if (file.size > MAX_FILE_SIZE) return `This file is ${formatFileSize(file.size)}. The limit is 20 MB.`;
  return null;
}

// ---------- Step 2: preview the first 10 rows, then confirm ----------

function Preview({
  record,
  onStarted,
  onCancelled,
  onSystemError,
}: {
  record: RecordImport;
  onStarted: (answer: RecordImport) => void;
  onCancelled: () => void;
  onSystemError: (message: string | null) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const problems = record.preview.filter((row) => row.problem).length;

  const start = async () => {
    setConfirming(false);
    setBusy(true);
    onSystemError(null);
    try {
      onStarted(await startImport(record.id));
    } catch (error) {
      onSystemError(errorMessage(error) ?? "The import couldn't be started. Try again.");
      setBusy(false);
    }
  };

  const cancel = async () => {
    setBusy(true);
    try {
      await cancelImport(record.id);
    } catch {
      // The file is removed by the server later anyway; just go back.
    }
    onCancelled();
  };

  return (
    <section className="panel">
      <h2>Check the first rows</h2>
      <p>
        <strong>{record.file_name}</strong> <span className="muted">· {formatFileSize(record.file_size)}</span>
        {record.rows_expected !== null ? (
          <span className="muted"> · about {formatCount(record.rows_expected)} rows</span>
        ) : null}
      </p>
      {record.ignored_columns.length > 0 ? (
        <p className="muted">
          These columns aren&apos;t imported: {record.ignored_columns.join(", ")}.
        </p>
      ) : null}
      {problems > 0 ? (
        <p className="muted">
          {problems} of these rows would be rejected; the reason is shown on each. Good rows are still
          saved.
        </p>
      ) : null}
      <ImportTable
        caption={`First ${record.preview.length} rows of ${record.file_name}`}
        rows={record.preview.map((row) => ({ row: row.row, values: row.values, note: row.problem }))}
        noteHeading="Problem"
      />
      <div className="actions">
        <button type="button" className="button" onClick={cancel} disabled={busy}>
          Choose another file
        </button>
        <button type="button" className="button button-primary" onClick={() => setConfirming(true)} disabled={busy}>
          Import
        </button>
      </div>
      <ConfirmDialog
        open={confirming}
        title="Import these readings?"
        confirmLabel="Import"
        onConfirm={start}
        onCancel={() => setConfirming(false)}
      >
        <p>
          Every good row in <strong>{record.file_name}</strong> is saved as a reading with the status
          Pending Seal.
        </p>
        <p>Saved readings can&apos;t be edited or deleted. A mistake is fixed later with a correction.</p>
      </ConfirmDialog>
    </section>
  );
}

// ---------- Step 3: progress, summary and rejected rows (REQ_NF02, REQ_F202, REQ_F203) ----------

function Progress({ record, onAnother }: { record: RecordImport; onAnother: () => void }) {
  const running = record.status === "Importing";
  const percent =
    record.status === "Done"
      ? 100
      : record.rows_expected
        ? Math.min(99, Math.floor((record.rows_done / record.rows_expected) * 100))
        : null;

  return (
    <>
      <section className="panel">
        <h2>
          {running ? "Saving the readings" : "Import summary"} <StatusBadge status={record.status} />
        </h2>
        <p>
          <strong>{record.file_name}</strong> <span className="muted">· uploaded by {record.uploaded_by}</span>
          {record.finished_at ? (
            <span className="muted"> · finished {formatDateTime(record.finished_at)}</span>
          ) : null}
        </p>
        {running ? (
          <ProgressBar
            percent={percent}
            label={`${formatCount(record.rows_done)} rows checked${
              record.rows_expected ? ` of about ${formatCount(record.rows_expected)}` : ""
            }`}
          />
        ) : null}
        {record.status === "Failed" ? (
          <Banner tone="danger">
            The import stopped: {record.error || "an unexpected error."} Rows saved before it stopped stay
            saved; import the file again to add the rest, and the saved ones are skipped.
          </Banner>
        ) : null}
        <dl className="summary">
          <div>
            <dt>Saved</dt>
            <dd>{formatCount(record.saved)}</dd>
            <dd className="muted">
              new readings, <StatusBadge status="Pending Seal" />
            </dd>
          </div>
          <div>
            <dt>Skipped</dt>
            <dd>{formatCount(record.duplicates)}</dd>
            <dd className="muted">already saved for the same logger and time</dd>
          </div>
          <div>
            <dt>Rejected</dt>
            <dd>{formatCount(record.rejected)}</dd>
            <dd className="muted">not saved, listed below with the reason</dd>
          </div>
        </dl>
        {!running ? (
          <div className="actions">
            <button type="button" className="button" onClick={onAnother}>
              Import another file
            </button>
            <Link className="button button-primary" href="/dashboard">
              Go to the dashboard
            </Link>
          </div>
        ) : null}
      </section>
      {!running && record.rejected > 0 ? <RejectedRows record={record} /> : null}
    </>
  );
}

function RejectedRows({ record }: { record: RecordImport }) {
  const [page, setPage] = useState(1);
  const [data, setData] = useState<RejectedRowsPage | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let stopped = false;
    setFailed(false);
    getRejectedRows(record.id, page)
      .then((answer) => !stopped && setData(answer))
      .catch(() => !stopped && setFailed(true));
    return () => {
      stopped = true;
    };
  }, [record.id, page]);

  const pages = data ? Math.max(1, Math.ceil(data.count / data.page_size)) : 1;

  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>Rejected rows</h2>
        <a className="button" href={rejectedRowsCsvUrl(record.id)} download>
          Download as CSV
        </a>
      </div>
      <p className="muted">Fix these rows in the downloaded file and import it again.</p>
      {failed ? (
        <Banner tone="danger">The rejected rows couldn&apos;t be loaded. Reload the page to try again.</Banner>
      ) : data === null ? (
        <p className="muted">Loading…</p>
      ) : (
        <>
          <ImportTable
            caption={`Rejected rows, page ${data.page} of ${pages}`}
            rows={data.results.map((row) => ({ row: row.row, values: row.values, note: row.reason }))}
            noteHeading="Reason"
          />
          <nav className="pager" aria-label="Rejected rows pages">
            <button type="button" className="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              Previous
            </button>
            <span className="muted">
              Page {data.page} of {pages} · {formatCount(data.count)} rows
            </span>
            <button type="button" className="button" disabled={page >= pages} onClick={() => setPage(page + 1)}>
              Next
            </button>
          </nav>
        </>
      )}
    </section>
  );
}

function ProgressBar({ percent, label }: { percent: number | null; label: string }) {
  return (
    <div className="progress">
      <div
        className="progress-track"
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent ?? undefined}
      >
        <div
          className={percent === null ? "progress-fill progress-unknown" : "progress-fill"}
          style={percent === null ? undefined : { width: `${percent}%` }}
        />
      </div>
      <span className="muted">{label}</span>
    </div>
  );
}
