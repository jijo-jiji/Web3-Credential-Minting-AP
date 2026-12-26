import type { Metadata } from "next";
import { Suspense } from "react";
import { VerifyView } from "@/components/verify/VerifyView";

export const metadata: Metadata = {
  title: "Verify a record | Immutal",
  description: "Check that a cold-chain temperature record hasn't changed since it was sealed on the blockchain.",
};

/**
 * UC010: the public verification page. Outside the (app) group, so it needs no login, account or
 * wallet (REQ_F401). /verify?id=REC-2027-000101 checks that record straight away, for links in
 * reports and certificates.
 */
export default function VerifyPage() {
  return (
    <main className="verify">
      <div className="verify-inner">
        <div className="brand">IMMUTAL</div>
        <h1>Verify a record</h1>
        <p className="muted">
          Enter a record ID to check that the record hasn&apos;t changed since it was sealed on the Ethereum
          blockchain. No account or crypto wallet is needed.
        </p>
        {/* useSearchParams in VerifyView needs a Suspense boundary. */}
        <Suspense fallback={null}>
          <VerifyView />
        </Suspense>
      </div>
    </main>
  );
}
