import Link from "next/link";
import { notFound } from "next/navigation";
import { canAccess, homeFor, labelFor } from "@/lib/nav";
import { getSession } from "@/lib/session";

/**
 * Placeholder for every menu page that isn't built yet, so the menu and the dashboard
 * cards already go to the right place. Each real page gets its own folder later,
 * for example app/(app)/import/page.tsx, which then takes over from this one.
 */
export default async function PlaceholderPage({ params }: { params: Promise<{ section: string[] }> }) {
  const { section } = await params;
  const path = `/${section.join("/")}`;
  const label = labelFor(path);
  if (!label) notFound();

  const session = await getSession();
  if (session.status === "signed-in" && !canAccess(session.user.role, path)) {
    return (
      <div className="page-header">
        <h1>{label}</h1>
        <p className="muted">Your role can&apos;t open this page.</p>
        <Link href={homeFor(session.user.role)}>Go to your home page</Link>
      </div>
    );
  }

  const detail = section.length > 1 ? decodeURIComponent(section.slice(1).join("/")) : null;

  return (
    <div className="page-header">
      <h1>
        {label}
        {detail ? <span className="muted"> · {detail}</span> : null}
      </h1>
      <p className="muted">This page is still to be built.</p>
    </div>
  );
}
