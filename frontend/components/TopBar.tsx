import Link from "next/link";
import { USE_MOCK } from "@/lib/api";
import { ROLE_LABELS } from "@/lib/nav";
import type { Session } from "@/lib/types";

/**
 * Top bar from SRS 3.1: Immutal name, company, user's name and role, Log out. Without a user
 * (the server can't be reached) it shows only the name.
 */
export function TopBar({ user, csrfToken }: { user: Session | null; csrfToken: string }) {
  return (
    <header className="topbar">
      <div className="topbar-group">
        <Link href="/" className="brand">
          IMMUTAL
        </Link>
        {user ? <span className="topbar-company">{user.company}</span> : null}
        {USE_MOCK ? (
          <span className="mock-pill" title="Mock mode is on (NEXT_PUBLIC_USE_MOCK=true): the figures are fake">
            Mock data
          </span>
        ) : null}
      </div>
      {user ? (
        <div className="topbar-group">
          <span>
            {user.name}
            <span className="muted"> · {ROLE_LABELS[user.role]}</span>
          </span>
          {USE_MOCK ? (
            <Link href="/login" className="button">
              Log out
            </Link>
          ) : (
            // Django's own log out, until the login screen (UC002) is built. Django only logs out
            // on a POST that carries the CSRF token, and then sends the browser to /login.
            <form method="post" action="/api-auth/logout/">
              <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
              <input type="hidden" name="next" value="/login" />
              <button type="submit" className="button">
                Log out
              </button>
            </form>
          )}
        </div>
      ) : null}
    </header>
  );
}
