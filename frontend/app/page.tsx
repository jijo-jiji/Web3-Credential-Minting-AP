import { redirect } from "next/navigation";
import { homeFor } from "@/lib/nav";
import { getSession } from "@/lib/session";

/** Sends each user to their role's home page (the operator lands on the dashboard). */
export default function Home() {
  redirect(homeFor(getSession().role));
}
