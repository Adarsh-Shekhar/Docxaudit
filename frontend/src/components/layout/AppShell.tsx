/** App shell (Phase 14.5): nav, org name, user menu, and the persistent
 * disclaimer banner (R-1) — non-dismissible by default: it appears on every
 * authenticated page, since every summary is descriptive, never a legal
 * conclusion. */
import { useState, type ReactNode } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "@/hooks/useAuth";
import { NotificationBell } from "@/components/NotificationBell";
import { useQueryClient } from "@tanstack/react-query";

function DisclaimerBanner() {
  return (
    <div
      role="note"
      data-testid="disclaimer-banner"
      className="border-b border-amber-300 bg-amber-50 px-4 py-2 text-center text-xs text-amber-900"
    >
      ⚠️ This tool provides automated, plain-language summaries only. It is not legal advice. Every
      entry traces to the source text — always verify against the original document before acting.
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { user, org, logout } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [menuOpen, setMenuOpen] = useState(false);

  const handleLogout = () => {
    logout();
    queryClient.clear();
    void navigate("/login");
  };

  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    `px-3 py-2 rounded text-sm transition-colors ${
      isActive
        ? "bg-slate-800 font-semibold text-brass-300"
        : "text-slate-300 hover:bg-slate-800 hover:text-brass-200"
    }`;

  return (
    <div className="flex min-h-screen flex-col bg-paper">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-slate-900 focus:px-3 focus:py-2 focus:text-sm focus:text-white"
      >
        Skip to main content
      </a>
      <DisclaimerBanner />
      <header className="flex items-center justify-between border-b-2 border-brass-600/70 bg-slate-900 px-4 py-3 text-slate-100 shadow-[0_2px_0_0_rgba(251,246,234,0.15)]">
        <div className="flex items-center gap-4">
          <Link
            to="/documents"
            className="font-display text-lg font-semibold uppercase tracking-widest text-brass-300"
          >
            Obligation Tracker
          </Link>
          <nav className="flex items-center gap-1">
            <NavLink to="/documents" className={navLinkClass}>
              Documents
            </NavLink>
            <NavLink to="/obligations" className={navLinkClass}>
              Obligations
            </NavLink>
            <NavLink to="/tasks" className={navLinkClass}>
              Tasks
            </NavLink>
            <NavLink to="/calendar" className={navLinkClass}>
              Calendar
            </NavLink>
          </nav>
        </div>
        <div className="flex items-center gap-1">
          <NotificationBell />
          <div className="relative">
          <button
            type="button"
            data-testid="user-menu-button"
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((open) => !open)}
            className="flex items-center gap-2 rounded px-3 py-2 text-sm hover:bg-slate-800"
          >
            <span className="font-medium">{user?.email ?? "…"}</span>
            <span className="rounded bg-slate-800 px-2 py-0.5 text-xs uppercase tracking-wide text-brass-300">
              {user?.role ?? "…"}
            </span>
          </button>
          {menuOpen && (
            <div className="absolute right-0 mt-1 w-48 rounded border border-slate-700 bg-slate-800 py-1 shadow-lg">
              <div className="border-b border-slate-700 px-3 py-2 text-xs text-slate-300">
                {org?.name ?? ""}
              </div>
              <button
                type="button"
                onClick={handleLogout}
                data-testid="logout-button"
                className="block w-full px-3 py-2 text-left text-sm text-slate-200 hover:bg-slate-700"
              >
                Log out
              </button>
            </div>
          )}
          </div>
        </div>
      </header>
      <main id="main-content" tabIndex={-1} className="flex-1 px-4 py-6">{children}</main>
    </div>
  );
}
