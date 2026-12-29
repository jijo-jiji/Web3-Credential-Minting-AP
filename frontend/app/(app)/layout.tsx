import { redirect } from "next/navigation";
import type { ReactNode } from "react";
import { Banner } from "@/components/Banner";
import { SideMenu } from "@/components/SideMenu";
import { TopBar } from "@/components/TopBar";
import { NAV } from "@/lib/nav";
import { getCsrfToken, getSession } from "@/lib/session";

/** The app shell every signed-in page shares: top bar plus the role's side menu. */
export default async function AppLayout({ children }: { children: ReactNode }) {
  const session = await getSession();
  // Nobody logged in: the Log in page, which brings them back once they are.
  if (session.status === "signed-out") redirect("/login");
  const user = session.status === "signed-in" ? session.user : null;

  return (
    <div className="shell">
      <TopBar user={user} csrfToken={await getCsrfToken()} />
      <div className="shell-body">
        <SideMenu items={user ? NAV[user.role] : []} />
        <main className="content">
          {user ? null : (
            <Banner tone="danger">
              The Immutal server can&apos;t be reached, so your account couldn&apos;t be checked. Start the
              server, then reload the page.
            </Banner>
          )}
          {children}
        </main>
      </div>
    </div>
  );
}
