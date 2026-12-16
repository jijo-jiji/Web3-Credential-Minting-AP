import type { Metadata } from "next";
import Link from "next/link";
import { USE_MOCK } from "@/lib/api";

export const metadata: Metadata = { title: "Log in | Immutal" };

/**
 * Until the login screen (UC002) is built, logging in uses Django's own login page. Next.js
 * passes /api-auth/ on to Django (next.config.ts), so that page opens on the app's own address,
 * the session cookie is the app's, and Django sends the browser back to the app afterwards.
 */
export default function LoginPage() {
  return (
    <main className="login">
      <div className="login-card">
        <div className="brand">IMMUTAL</div>
        <h1>Log in</h1>
        {USE_MOCK ? (
          <>
            <p className="muted">
              Mock mode is on (NEXT_PUBLIC_USE_MOCK=true), so the app signs you in as a mock user.
            </p>
            <Link href="/" className="button button-primary">
              Back to the app
            </Link>
          </>
        ) : (
          <>
            <p className="muted">
              Log in with your Immutal account. Until the login screen is built, this opens the server&apos;s
              own login page.
            </p>
            <p className="muted">
              Logged in but sent back here? Your account isn&apos;t linked to a company yet: ask your company
              admin.
            </p>
            {/* A plain link, not next/link: the page comes from Django, not from Next.js. */}
            <a href="/api-auth/login/?next=/" className="button button-primary">
              Log in
            </a>
          </>
        )}
      </div>
    </main>
  );
}
