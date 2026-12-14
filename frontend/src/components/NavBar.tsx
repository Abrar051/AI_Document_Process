"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/lib/auth";

const links = [
  { href: "/", label: "Workspace" },
  { href: "/invoices", label: "Invoices" },
  { href: "/settings", label: "Provider settings" },
];

export default function NavBar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, status, logout } = useAuth();
  const [loggingOut, setLoggingOut] = useState(false);

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logout();
      router.replace("/login");
    } finally {
      setLoggingOut(false);
    }
  }

  return (
    <header className="app-nav">
      <div className="nav-inner">
        <Link href={status === "authenticated" ? "/" : "/login"} className="brand">
          <span className="brand-mark">DI</span>
          <span>Document intelligence</span>
        </Link>
        <div className="nav-right">
          {status === "authenticated" ? (
            <>
              <nav className="nav-menu" aria-label="Main navigation">
                {links.map((link) => (
                  <Link key={link.href} href={link.href} className={pathname === link.href ? "nav-link active" : "nav-link"}>
                    {link.label}
                  </Link>
                ))}
              </nav>
              <div className="nav-user">
                <span className="user-chip">{user?.username}</span>
                <button type="button" className="logout-button" onClick={() => void handleLogout()} disabled={loggingOut}>
                  {loggingOut ? "Signing out…" : "Sign out"}
                </button>
              </div>
            </>
          ) : status === "anonymous" ? (
            <nav className="nav-menu" aria-label="Account">
              <Link href="/login" className={pathname === "/login" ? "nav-link active" : "nav-link"}>Sign in</Link>
            </nav>
          ) : null}
        </div>
      </div>
    </header>
  );
}
