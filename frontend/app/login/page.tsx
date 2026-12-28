import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { LoginForm } from "@/components/login/LoginForm";
import { SealedLog } from "@/components/login/SealedLog";
import { USE_MOCK } from "@/lib/api";
import { getCsrfToken, getSession } from "@/lib/session";

export const metadata: Metadata = { title: "Log in | Immutal" };

/** UC002: the login screen. Anyone already logged in goes straight to their home page. */
export default async function LoginPage() {
  const session = await getSession();
  if (session.status === "signed-in" && !USE_MOCK) redirect("/");

  return (
    <main className="login">
      <div className="login-panel">
        <div className="brand">IMMUTAL</div>
        <div className="login-body">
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
              <LoginForm serverDown={session.status === "unreachable"} csrfToken={await getCsrfToken()} />
              <p className="login-help">Can&apos;t log in? Ask your company admin.</p>
            </>
          )}
        </div>
      </div>
      <SealedLog />
    </main>
  );
}
