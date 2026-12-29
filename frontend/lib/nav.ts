import type { NavItem, Role } from "./types";

/**
 * The side menu of each role, from the SRS screen list (section 3.1).
 * A user sees, and can open, only the pages of their own role.
 * The first item is the page the role lands on after login.
 */
export const NAV: Record<Role, NavItem[]> = {
  company_admin: [
    { href: "/users", label: "Users" },
    { href: "/products", label: "Products and rules" },
    { href: "/seals", label: "Seal history" },
  ],
  operator: [
    { href: "/dashboard", label: "Dashboard" },
    { href: "/import", label: "Import records" },
    { href: "/sheets", label: "Google Sheets sync" },
    { href: "/records", label: "Records" },
    { href: "/shipments", label: "Shipments" },
    // TC022.1 has the operator open the open excursion cases from the dashboard.
    { href: "/excursions", label: "Excursion cases" },
  ],
  qa_officer: [
    { href: "/excursions", label: "Excursion cases" },
    { href: "/records", label: "Records" },
    { href: "/seals", label: "Seal history" },
    { href: "/reports", label: "Reports" },
  ],
  receiver: [{ href: "/shared-shipments", label: "Shared shipments" }],
};

export const ROLE_LABELS: Record<Role, string> = {
  company_admin: "Company Admin",
  operator: "Operator",
  qa_officer: "QA Officer",
  receiver: "Receiver",
};

/** The page a role lands on. */
export function homeFor(role: Role): string {
  return NAV[role][0].href;
}

/** True when the role's menu has the page at the start of this path. */
export function canAccess(role: Role, path: string): boolean {
  const first = firstSegment(path);
  return NAV[role].some((item) => firstSegment(item.href) === first);
}

/** The menu label for a path, from any role's menu, or null if no menu has it. */
export function labelFor(path: string): string | null {
  const first = firstSegment(path);
  for (const items of Object.values(NAV)) {
    const match = items.find((item) => firstSegment(item.href) === first);
    if (match) return match.label;
  }
  return null;
}

function firstSegment(path: string): string {
  return path.split("?")[0].split("/").filter(Boolean)[0] ?? "";
}
