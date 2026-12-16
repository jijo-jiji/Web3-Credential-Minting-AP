import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { ImportView } from "@/components/import/ImportView";
import { canAccess, homeFor } from "@/lib/nav";
import { getSession } from "@/lib/session";

export const metadata: Metadata = { title: "Import records | Immutal" };

// UC004: import temperature records from a .csv or .xlsx file.
export default async function ImportPage() {
  const session = await getSession();
  // The server can't be reached: the layout's banner says so, and there's nothing to import into.
  if (session.status !== "signed-in") return <div className="page-header"><h1>Import records</h1></div>;
  const { role } = session.user;

  if (!canAccess(role, "/import")) {
    return (
      <div className="page-header">
        <h1>Import records</h1>
        <p className="muted">Importing records is for operators.</p>
        <Link href={homeFor(role)}>Go to your home page</Link>
      </div>
    );
  }

  return (
    <>
      <div className="page-header">
        <h1>Import records</h1>
        <p className="muted">
          Add temperature readings from a .csv or .xlsx file of up to 20 MB. Saved readings can&apos;t be
          edited or deleted afterwards.
        </p>
      </div>
      {/* useSearchParams in ImportView needs a Suspense boundary. */}
      <Suspense fallback={null}>
        <ImportView />
      </Suspense>
    </>
  );
}
