import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { canAccess, homeFor, labelFor } from "@/lib/nav";
import { getSession } from "@/lib/session";

type Props = { params: Promise<{ section: string[] }> };

/** What each page will do, until it's built and has its own folder. */
const PLANNED: Record<string, string> = {
  // UC003
  users: "You'll add your staff and receivers here, and give each one a role.",
  // UC013
  products: "You'll set the lowest and highest temperature allowed for each product here.",
  // UC009
  seals: "Every daily seal will be listed here, with its number of records, Merkle root, transaction and status.",
  // UC005
  sheets: "You'll link a Google Sheet here and sync its new rows, by hand or every hour.",
  // UC007
  records: "Saved temperature records will be listed here, with their seal status and any corrections.",
  // UC017, UC018
  shipments: "You'll create shipments here and record every handover until delivery.",
  // UC015, UC016
  excursions: "Readings outside a product's temperature range will be listed here as cases for the QA officer to investigate.",
  // UC023
  reports: "You'll make GDP compliance reports here, as a PDF for a shipment or a storage location.",
  // UC019, UC020
  "shared-shipments": "The shipments shared with you will be listed here, for you to confirm or reject each delivery.",
};

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const label = labelFor((await params).section[0]);
  return { title: label ? `${label} | Immutal` : "Immutal" };
}

/**
 * Placeholder for every menu page that isn't built yet, so the menu and the dashboard
 * cards already go to the right place. Each real page gets its own folder later,
 * for example app/(app)/import/page.tsx, which then takes over from this one.
 */
export default async function PlaceholderPage({ params }: Props) {
  const { section } = await params;
  const path = `/${section.join("/")}`;
  const label = labelFor(path);
  if (!label) notFound();

  const session = await getSession();
  const role = session.status === "signed-in" ? session.user.role : null;
  if (role !== null && !canAccess(role, path)) {
    return (
      <div className="page-header">
        <h1>{label}</h1>
        <p className="muted">Your role can&apos;t open this page.</p>
        <Link href={homeFor(role)}>Go to your home page</Link>
      </div>
    );
  }

  const detail = section.length > 1 ? decodeURIComponent(section.slice(1).join("/")) : null;
  const home = role === null ? null : homeFor(role);

  return (
    <>
      <div className="page-header">
        <h1>
          {label}
          {detail ? <span className="muted"> · {detail}</span> : null}
        </h1>
      </div>
      <section className="panel">
        <h2>This page isn&apos;t built yet</h2>
        <p className="muted">{PLANNED[section[0]]}</p>
        {home !== null && home !== `/${section[0]}` ? (
          <Link href={home} className="button">
            Go to {labelFor(home)}
          </Link>
        ) : null}
      </section>
    </>
  );
}
