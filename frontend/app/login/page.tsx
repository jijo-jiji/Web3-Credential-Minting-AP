import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Log in | Immutal" };

/** Placeholder until the login and roles module (UC002) is built. */
export default function LoginPage() {
  return (
    <main className="login">
      <div className="login-card">
        <div className="brand">IMMUTAL</div>
        <h1>Log in</h1>
        <p className="muted">
          The login page comes with the login and roles module (UC002). Until then the app signs you in as
          a mock user.
        </p>
        <Link href="/" className="button button-primary">
          Back to the app
        </Link>
      </div>
    </main>
  );
}
