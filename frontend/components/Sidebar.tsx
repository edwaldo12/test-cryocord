"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Health } from "@/lib/types";

const LINKS = [
  { href: "/", label: "Dashboard" },
  { href: "/leads", label: "Leads" },
  { href: "/contracts", label: "Contracts" },
];

export function Sidebar() {
  const pathname = usePathname();
  const [health, setHealth] = useState<Health | null>(null);

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth(null));
  }, [pathname]);

  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">C</div>
        <div>
          <div className="brand-name">Cryocord CRM</div>
          <div className="brand-sub">ERPNext-connected</div>
        </div>
      </div>

      <div className="nav-section">Workspace</div>
      {LINKS.map((link) => {
        const active = link.href === "/" ? pathname === "/" : pathname.startsWith(link.href);
        return (
          <Link key={link.href} href={link.href} className={`nav-link${active ? " active" : ""}`}>
            {link.label}
          </Link>
        );
      })}

      <div className="sidebar-footer">
        <div className="flag">
          <span className={`dot ${health?.erpnext_reachable ? "green" : "red"}`} />
          ERPNext: {health ? `${health.erpnext_mode}` : "…"}
          {health ? (health.erpnext_reachable ? " · reachable" : " · down") : ""}
        </div>
      </div>
    </aside>
  );
}
