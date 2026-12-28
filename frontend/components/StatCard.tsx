import Link from "next/link";
import type { ReactNode } from "react";

interface StatCardProps {
  label: string;
  value: ReactNode;
  /** The list this card opens (REQ_F702). Leave it out when the user's role can't open that list. */
  href?: string;
  caption?: ReactNode;
  /** Extra content under the card, outside its main link, such as another link. */
  footer?: ReactNode;
}

export function StatCard({ label, value, href, caption, footer }: StatCardProps) {
  const body = (
    <>
      <div className="card-label">{label}</div>
      <div className="card-value">{value}</div>
      {caption ? <div className="card-caption">{caption}</div> : null}
    </>
  );

  return (
    <section className="card" aria-label={label}>
      {href ? (
        <Link href={href} className="card-main">
          {body}
          {/* Shows which cards open a list. */}
          <svg className="icon card-arrow" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M9 6l6 6-6 6" />
          </svg>
        </Link>
      ) : (
        <div className="card-main">{body}</div>
      )}
      {footer ? <div className="card-footer">{footer}</div> : null}
    </section>
  );
}
