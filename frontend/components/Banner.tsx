import type { ReactNode } from "react";

export function Banner({ tone, children }: { tone: "danger" | "warning"; children: ReactNode }) {
  return (
    <div className={`banner banner-${tone}`} role={tone === "danger" ? "alert" : "status"}>
      {children}
    </div>
  );
}
