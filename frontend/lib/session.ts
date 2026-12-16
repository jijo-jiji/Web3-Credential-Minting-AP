import { ROLE_LABELS } from "./nav";
import type { Role, Session } from "./types";

/**
 * Stand-in for the signed-in user until the login and roles module (UC002) is built.
 * Set NEXT_PUBLIC_MOCK_ROLE in .env.local to see another role's menu.
 * When login works, replace this with the user returned by the Django session.
 */
export function getSession(): Session {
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
