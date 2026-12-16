import type { ReactNode } from "react";
import { SideMenu } from "@/components/SideMenu";
import { TopBar } from "@/components/TopBar";
import { NAV } from "@/lib/nav";
import { getSession } from "@/lib/session";

/** The app shell every signed-in page shares: top bar plus the role's side menu. */
export default function AppLayout({ children }: { children: ReactNode }) {
  const session = getSession();

  return (
    <div className="shell">
      <TopBar session={session} />
      <div className="shell-body">
        <SideMenu items={NAV[session.role]} />
        <main className="content">{children}</main>
      </div>
    </div>
  );
}
