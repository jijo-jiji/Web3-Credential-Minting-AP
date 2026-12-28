// One line icon for each menu page of lib/nav.ts, drawn on a 24 by 24 grid.
const TRUCK =
  "M5.5 17H3V6h11v11H9.5M14 10h4l3 3.5V17h-1.5M15.5 17H14M5.5 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0M15.5 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0";

const PATHS: Record<string, string> = {
  "/dashboard": "M4 4h7v9H4zM14 4h6v5h-6zM14 12h6v8h-6zM4 16h7v4H4z",
  "/import": "M12 4v11M7.5 10.5 12 15l4.5-4.5M4 16v4h16v-4",
  "/sheets": "M4 5h16v14H4zM4 10h16M4 14.5h16M10 10v9",
  "/records": "M9.5 13.6V5.5a2.5 2.5 0 0 1 5 0v8.1a4.5 4.5 0 1 1-5 0zM12 10v7",
  "/shipments": TRUCK,
  "/shared-shipments": TRUCK,
  "/excursions": "M12 4 21 20H3zM12 10v4.5M12 17.2v.1",
  "/seals": "M12 3l7.5 3v5.5c0 4.6-3.1 8-7.5 9.5-4.4-1.5-7.5-4.9-7.5-9.5V6zM8.5 12l2.5 2.5 4.5-5",
  "/reports": "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6",
  "/products": "M4 7h9M17 7h3M13 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0M4 17h3M11 17h9M7 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
  "/users":
    "M9 11.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2.5 20c0-3.6 2.9-5.5 6.5-5.5s6.5 1.9 6.5 5.5M16 4.9a3.5 3.5 0 0 1 0 6.2M18 14.9c2.1.7 3.5 2.3 3.5 5.1",
};

/** The icon beside a menu item. The item's name is always shown too, so screen readers skip this. */
export function MenuIcon({ href }: { href: string }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[href]} />
    </svg>
  );
}
