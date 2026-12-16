import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { DashboardSkeleton } from "@/components/dashboard/DashboardSkeleton";
import { DashboardView } from "@/components/dashboard/DashboardView";
import { canAccess, homeFor } from "@/lib/nav";
import { getSession } from "@/lib/session";

export const metadata: Metadata = { title: "Dashboard | Immutal" };

export default async function DashboardPage() {
  const session = await getSession();
  // The layout has sent anyone not logged in to the Log in page. When the server can't be
  // reached the role is unknown, and the dashboard shows its loading error (TC022.2).
  const role = session.status === "signed-in" ? session.user.role : null;

  if (role !== null && !canAccess(role, "/dashboard")) {
    return (
      <div className="page-header">
        <h1>Dashboard</h1>
        <p className="muted">The dashboard is for operators.</p>
        <Link href={homeFor(role)}>Go to your home page</Link>
      </div>
    );
  }

  return (
    <>
      <div className="page-header">
        <h1>Dashboard</h1>
        <p className="muted">The day&apos;s work at a glance. Select a card to open its list.</p>
      </div>
      <Suspense fallback={<DashboardSkeleton />}>
        <DashboardView role={role} />
      </Suspense>
    </>
  );
}
