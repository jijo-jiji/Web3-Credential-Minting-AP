"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { MenuIcon } from "@/components/MenuIcon";
import type { NavItem } from "@/lib/types";

/** Side menu with only the pages of the user's role (SRS 3.1). */
export function SideMenu({ items }: { items: NavItem[] }) {
  const pathname = usePathname();

  return (
    <nav className="sidemenu" aria-label="Main menu">
      {items.map((item) => {
        const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
        return (
          <Link key={item.href} href={item.href} aria-current={active ? "page" : undefined}>
            <MenuIcon href={item.href} />
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
