import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { DashboardSkeleton } from "@/components/dashboard/DashboardSkeleton";
import { DashboardView } from "@/components/dashboard/DashboardView";
import { canAccess, homeFor } from "@/lib/nav";
import { getSession } from "@/lib/session";

export const metadata: Metadata = { title: "Dashboard | Immutal" };

export default function DashboardPage() {
  const session = getSession();

  if (!canAccess(session.role, "/dashboard")) {
    return (
      <div className="page-header">
        <h1>Dashboard</h1>
        <p className="muted">The dashboard is for operators.</p>
        <Link href={homeFor(session.role)}>Go to your home page</Link>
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
        <DashboardView role={session.role} />
      </Suspense>
    </>
  );
}
