import Link from "next/link";
import { USE_MOCK } from "@/lib/api";
import { ROLE_LABELS } from "@/lib/nav";
import type { Session } from "@/lib/types";

/** Top bar from SRS 3.1: Immutal name, company, user's name and role, Log out. */
export function TopBar({ session }: { session: Session }) {
  return (
    <header className="topbar">
      <div className="topbar-group">
        <Link href="/" className="brand">
          IMMUTAL
        </Link>
        <span className="topbar-company">{session.company}</span>
        {USE_MOCK ? (
          <span className="mock-pill" title="The figures are fake until the Django endpoint is connected">
            Mock data
          </span>
        ) : null}
      </div>
      <div className="topbar-group">
        <span>
          {session.name}
          <span className="muted"> · {ROLE_LABELS[session.role]}</span>
        </span>
        <Link href="/login" className="button">
          Log out
        </Link>
      </div>
    </header>
  );
}
