import { cookies } from "next/headers";
import { cache } from "react";
import { getSignedInUser, USE_MOCK } from "./api";
import { ROLE_LABELS } from "./nav";
import type { Role, Session } from "./types";

/** Who is using the app, for the pages rendered on the server. */
export type SessionState =
  /** Logged in to Django, with a company and a role. */
  | { status: "signed-in"; user: Session }
  /** Nobody logged in, or an account not linked to a company yet: they go to the Log in page. */
  | { status: "signed-out" }
  /** Django couldn't be asked, for example because it isn't running. */
  | { status: "unreachable" };

/**
 * The user logged in to Django, asked once per page load (GET /api/v1/me/). It decides what
 * the page shows: the top bar, the role's side menu and which pages open. It doesn't keep the
 * data safe: Django checks the role and company on every API call (REQ_NF04).
 *
 * In mock mode (NEXT_PUBLIC_USE_MOCK=true) everyone is the mock operator below.
 */
export const getSession = cache(async (): Promise<SessionState> => {
  if (USE_MOCK) return { status: "signed-in", user: mockUser() };
  const cookieStore = await cookies();
  try {
    const user = await getSignedInUser(cookieStore.toString());
    return user ? { status: "signed-in", user } : { status: "signed-out" };
  } catch {
    return { status: "unreachable" };
  }
});

/** Django's CSRF token from the browser's cookie, which the log in and Log out forms must send back. */
export async function getCsrfToken(): Promise<string> {
  return (await cookies()).get("csrftoken")?.value ?? "";
}

/** The mock operator. Set NEXT_PUBLIC_MOCK_ROLE in .env.local to see another role's menu. */
function mockUser(): Session {
  const role = process.env.NEXT_PUBLIC_MOCK_ROLE;
  return {
    name: "Aiman",
    role: isRole(role) ? role : "operator",
    company: "ColdLink Logistics Sdn Bhd",
  };
}

function isRole(value: string | undefined): value is Role {
  return !!value && value in ROLE_LABELS;
}
