"use client";

import { useRef, useState, type FormEvent } from "react";
import { Banner } from "@/components/Banner";
import { ApiError, errorMessage, logIn } from "@/lib/api";

const UNREACHABLE = "The Immutal server can't be reached. Check that it's running, then try again.";

/**
 * UC002, the login screen: username and password, checked by Django's own session login.
 * Still to come with UC002: login by email (REQ_F104), the lock after 5 failed tries (REQ_F105)
 * and resetting a forgotten password (REQ_F106).
 *
 * `serverDown`: the page already found that Django can't be reached, so say so before anyone types.
 */
export function LoginForm({ serverDown, csrfToken }: { serverDown: boolean; csrfToken: string }) {
  const usernameRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const [missing, setMissing] = useState({ username: false, password: false });
  const [problem, setProblem] = useState<string | null>(serverDown ? UNREACHABLE : null);
  const [passwordShown, setPasswordShown] = useState(false);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    // Read from the fields themselves: a password manager can fill them in without React noticing.
    const username = usernameRef.current?.value.trim() ?? "";
    const password = passwordRef.current?.value ?? "";
    setMissing({ username: !username, password: !password });
    setProblem(null);
    if (!username || !password) {
      (username ? passwordRef : usernameRef).current?.focus();
      return;
    }

    setBusy(true);
    // Hidden again before it's sent, so the browser doesn't remember it as ordinary text.
    setPasswordShown(false);
    try {
      if (await logIn(username, password)) {
        // "/" opens the page for the user's role (REQ_F104). It's a full page load that replaces the
        // login screen, so Back doesn't return to it.
        window.location.replace("/");
        return;
      }
      // Never says which of the two was wrong: that would tell a stranger which usernames exist.
      setProblem("Wrong username or password. Try again.");
      passwordRef.current?.select();
    } catch (error) {
      setProblem(loginProblem(error));
    }
    setBusy(false);
  };

  return (
    // The action and the two hidden fields are only used if someone submits before the page's script
    // has loaded. Without them the browser would put the password in the address.
    <form className="login-form" method="post" action="/api-auth/login/" onSubmit={submit} noValidate>
      <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
      <input type="hidden" name="next" value="/" />
      {problem ? <Banner tone="danger">{problem}</Banner> : null}

      <div className="field">
        <label htmlFor="username">Username</label>
        <input
          ref={usernameRef}
          id="username"
          name="username"
          type="text"
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          autoFocus
          aria-invalid={missing.username || undefined}
          aria-describedby={missing.username ? "username-error" : undefined}
        />
        {missing.username ? (
          <span id="username-error" className="field-error">
            Enter your username.
          </span>
        ) : null}
      </div>

      <div className="field">
        <label htmlFor="password">Password</label>
        <div className="password-box">
          <input
            ref={passwordRef}
            id="password"
            name="password"
            type={passwordShown ? "text" : "password"}
            autoComplete="current-password"
            autoCapitalize="none"
            spellCheck={false}
            aria-invalid={missing.password || undefined}
            aria-describedby={missing.password ? "password-error" : undefined}
          />
          <button type="button" onClick={() => setPasswordShown((shown) => !shown)}>
            {passwordShown ? "Hide" : "Show"}
            <span className="visually-hidden"> password</span>
          </button>
        </div>
        {missing.password ? (
          <span id="password-error" className="field-error">
            Enter your password.
          </span>
        ) : null}
      </div>

      {/* aria-disabled, not disabled: a disabled button would lose the keyboard focus. */}
      <button type="submit" className="button button-primary" aria-disabled={busy}>
        {busy ? "Logging in…" : "Log in"}
      </button>
    </form>
  );
}

function loginProblem(error: unknown): string {
  // Right password, but Django says the account isn't linked to a company yet.
  const detail = errorMessage(error);
  if (detail) return detail;
  // A setup problem, not the user's: see "Run it" in frontend/README.md.
  if (error instanceof ApiError && error.status === 403)
    return "The server didn't accept the login from this address (CSRF_TRUSTED_ORIGINS). Ask the administrator.";
  return UNREACHABLE;
}
