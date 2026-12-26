"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { verifyRecord, type VerifyOutcome } from "@/lib/api";
import { formatDate, formatDateTime, formatTemperature } from "@/lib/format";
import { StatusBadge } from "@/components/StatusBadge";

// The record ID format of the SRS and STP, for example REC-2027-000101.
const RECORD_ID = /^REC-\d{4}-\d{6,}$/;

const TONE = { VERIFIED: "verified", MISMATCH: "mismatch", PENDING: "pending" } as const;

/** SCN-10: enter a record ID, select Verify, see the result banner and the record's values. */
export function VerifyView() {
  const router = useRouter();
  const pathname = usePathname();
  const idParam = useSearchParams().get("id") ?? "";
  const [input, setInput] = useState(idParam);
  const [fieldError, setFieldError] = useState("");
  const [checking, setChecking] = useState(false);
  const [outcome, setOutcome] = useState<VerifyOutcome | null>(null);

  // The ID in the address is the one checked, so a result can be shared or reloaded.
  useEffect(() => {
    if (!idParam) return;
    let cancelled = false;
    setInput(idParam);
    setChecking(true);
    setOutcome(null);
    verifyRecord(idParam).then((result) => {
      if (!cancelled) {
        setOutcome(result);
        setChecking(false);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [idParam]);

  function submit(event: FormEvent) {
    event.preventDefault();
    const id = input.trim().toUpperCase();
    if (!RECORD_ID.test(id)) {
      // Caught here so a typo doesn't use up the rate limit (REQ_NF13).
      setFieldError("Enter a record ID like REC-2027-000101.");
      return;
    }
    setFieldError("");
    if (id === idParam) {
      // The same ID again: check again (the record may have been sealed since).
      setChecking(true);
      verifyRecord(id).then((result) => {
        setOutcome(result);
        setChecking(false);
      });
    } else {
      router.replace(`${pathname}?id=${encodeURIComponent(id)}`, { scroll: false });
    }
  }

  return (
    <>
      <form className="verify-form" onSubmit={submit} noValidate>
        <div className="field">
          <label htmlFor="record-id">Record ID</label>
          <input
            id="record-id"
            name="id"
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder="REC-2027-000101"
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            aria-invalid={fieldError ? true : undefined}
            aria-describedby={fieldError ? "record-id-error" : undefined}
          />
          {fieldError ? (
            <p id="record-id-error" className="field-error">
              {fieldError}
            </p>
          ) : null}
        </div>
        <button type="submit" className="button button-primary" disabled={checking}>
          {checking ? "Checking…" : "Verify"}
        </button>
      </form>

      <div aria-live="polite">
        {checking ? <p className="muted">Checking the record against the blockchain…</p> : null}
        {!checking && outcome ? <Outcome outcome={outcome} /> : null}
      </div>
    </>
  );
}

function Outcome({ outcome }: { outcome: VerifyOutcome }) {
  if (outcome.kind !== "result") {
    return (
      <div className="banner banner-danger" role="alert">
        {outcome.message}
      </div>
    );
  }
  const { result, message, record, seal } = outcome.data;
  const values: [string, string][] = [
    ["Record ID", record.id],
    ["Type", record.type],
    ["Company", record.company],
    ["Recorded", formatDateTime(record.recorded_at)],
  ];
  if (record.temperature_c !== null) values.push(["Temperature", formatTemperature(record.temperature_c)]);
  if (record.product) values.push(["Product", record.product]);
  if (record.logger) values.push(["Data logger", record.logger]);
  if (record.location) values.push(["Location", record.location]);

  return (
    <section className={`verify-result verify-${TONE[result]}`} aria-label="Verification result">
      <div className="verify-banner" role={result === "MISMATCH" ? "alert" : "status"}>
        <StatusBadge status={result} />
        <p>{message.replace(`${result}: `, "")}</p>
      </div>

      <dl className="summary verify-values">
        {values.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>

      {seal ? (
        <dl className="summary verify-values verify-proof">
          <div>
            <dt>Seal date</dt>
            <dd>{formatDate(seal.date)}</dd>
          </div>
          <div>
            <dt>Transaction</dt>
            <dd className="mono">
              {seal.tx_url ? (
                <a href={seal.tx_url} target="_blank" rel="noreferrer">
                  {shortHash(seal.tx_hash)} on Sepolia Etherscan
                </a>
              ) : (
                "Not recorded"
              )}
            </dd>
          </div>
          <div>
            <dt>Merkle root</dt>
            <dd className="mono">{seal.merkle_root}</dd>
          </div>
          <div>
            <dt>Fingerprint</dt>
            <dd className="mono">{record.fingerprint}</dd>
          </div>
          <div>
            <dt>Contract</dt>
            <dd className="mono">{seal.contract_address}</dd>
          </div>
        </dl>
      ) : null}
      {/* UC012: Download Certificate, offered only for VERIFIED, comes with the certificate module. */}
    </section>
  );
}

function shortHash(hash: string): string {
  return hash.length > 14 ? `${hash.slice(0, 8)}…${hash.slice(-6)}` : hash;
}
