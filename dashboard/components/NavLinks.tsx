"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const PAGES = [
  { href: "/", label: "Overview" },
  { href: "/campaigns", label: "Campaigns" },
  { href: "/takedowns", label: "Takedowns" },
  { href: "/official-links", label: "Official INEC websites" },
  { href: "/check", label: "Check a link" },
  { href: "/learn", label: "Spot the fake" },
  { href: "/trends", label: "What people check" },
  { href: "/accuracy", label: "How accurate" },
  { href: "/tour", label: "Tour" },
  { href: "/week", label: "This week" },
  { href: "/verify", label: "Verify" },
];

// No prefetching: on a slow mobile connection, loading every page in the background costs real data.
export function NavLinks() {
  const path = usePathname();
  return (
    <ul className="nav-list">
      {PAGES.map(({ href, label }) => {
        const current = href === "/" ? path === "/" : path === href || path.startsWith(`${href}/`);
        return (
          <li key={href}>
            <Link href={href} prefetch={false} aria-current={current ? "page" : undefined}>
              {label}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
