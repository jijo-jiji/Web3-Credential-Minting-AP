import { redirect } from "next/navigation";
import { homeFor } from "@/lib/nav";
import { getSession } from "@/lib/session";

/** Sends each user to their role's home page (the operator lands on the dashboard). */
export default async function Home() {
  const session = await getSession();
  if (session.status === "signed-out") redirect("/login");
  // If the server can't be reached, the dashboard shows its loading error, with Retry.
  redirect(session.status === "signed-in" ? homeFor(session.user.role) : "/dashboard");
}
