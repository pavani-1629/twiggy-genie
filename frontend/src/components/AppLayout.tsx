import React from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { Compass, LogOut, MapPin, MessageSquare, Package, User, Wallet } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { formatINR, getDietMeta } from "../lib/format";
import { BrandLogo } from "./BrandLogo";

export { BrandLogo as BrandMark } from "./BrandLogo";

const NAV_ITEMS = [
  { to: "/", label: "Order Desk", shortLabel: "Order", icon: MessageSquare, end: true },
  { to: "/explore", label: "Explore", shortLabel: "Explore", icon: Compass, end: false },
  { to: "/orders", label: "Orders", shortLabel: "Orders", icon: Package, end: false },
  { to: "/profile", label: "Profile", shortLabel: "Profile", icon: User, end: false },
] as const;

export function AppLayout({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const dietMeta = getDietMeta(user?.diet ?? "veg");
  const initials = (user?.name || user?.email || "TG").slice(0, 2).toUpperCase();

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="flex min-h-screen bg-[#F7F4FF] text-[#29243D]">
      {/* Desktop Left Sidebar */}
      <aside className="sticky top-0 hidden h-screen w-[248px] shrink-0 flex-col justify-between border-r border-[#E7E1F6] bg-white px-4 py-5 lg:flex">
        <div className="space-y-7">
          <NavLink to="/" className="block px-1.5 focus:outline-none">
            <BrandLogo tone="light" iconSize={40} subtitle="Taste · Discover" />
          </NavLink>

          <nav className="space-y-1" aria-label="Primary navigation">
            <div className="mb-2 px-3 text-[10px] font-bold uppercase tracking-[0.18em] text-[#8E84AD]">
              Menu
            </div>
            {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  `group flex items-center gap-3 rounded-2xl px-3.5 py-2.5 text-[13px] font-semibold transition-all ${
                    isActive
                      ? "bg-[#29243D] text-white shadow-[0_10px_22px_-12px_rgba(41,36,61,0.55)]"
                      : "text-[#585075] hover:bg-[#EFEAFF] hover:text-[#29243D]"
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <span
                      className={`flex h-7 w-7 items-center justify-center rounded-xl transition ${
                        isActive
                          ? "bg-[#FF875E]/20 text-[#FF875E]"
                          : "bg-[#F7F4FF] text-[#7055C7] group-hover:bg-white"
                      }`}
                    >
                      <Icon className="h-4 w-4" />
                    </span>
                    <span className="flex-1">{label}</span>
                    {isActive && (
                      <span className="h-1.5 w-1.5 rounded-full bg-[#FF875E]" aria-hidden="true" />
                    )}
                  </>
                )}
              </NavLink>
            ))}
          </nav>
        </div>

        <div className="space-y-3">
          {user && (
            <div className="rounded-2xl border border-[#E7E1F6] bg-[#F7F4FF] p-3.5">
              <div className="flex items-center gap-2.5">
                <div className="tg-gradient flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-xs font-extrabold text-white shadow-sm">
                  {initials}
                </div>
                <div className="min-w-0">
                  <div className="truncate text-xs font-bold text-[#29243D]">
                    {user.name || "Food Explorer"}
                  </div>
                  <div className="truncate text-[11px] text-[#6F668E]">
                    {user.email || "Guest profile"}
                  </div>
                </div>
              </div>

              <div className="mt-3 flex flex-wrap gap-1.5">
                <span
                  className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${dietMeta.badgeClass}`}
                >
                  <span className={`h-1.5 w-1.5 rounded-full ${dietMeta.dotColor}`} />
                  {dietMeta.label}
                </span>
                {user.city && (
                  <span className="inline-flex items-center gap-1 rounded-full border border-[#E7E1F6] bg-white px-2 py-0.5 text-[10px] font-semibold text-[#29243D]">
                    <MapPin className="h-2.5 w-2.5 text-[#FF875E]" />
                    {user.city}
                  </span>
                )}
                {user.budget && (
                  <span className="inline-flex items-center gap-1 rounded-full border border-[#FFD3BE] bg-[#FFF0E8] px-2 py-0.5 text-[10px] font-semibold text-[#B94D27]">
                    <Wallet className="h-2.5 w-2.5" />
                    {formatINR(user.budget)}
                  </span>
                )}
              </div>
            </div>
          )}

          <button
            type="button"
            onClick={handleLogout}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-[#E7E1F6] bg-white px-3.5 py-2 text-xs font-semibold text-[#585075] transition hover:border-[#FFD3BE] hover:bg-[#FFF0E8] hover:text-[#B94D27]"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile & Tablet Top Header */}
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-[#E7E1F6] bg-white/95 px-4 backdrop-blur lg:hidden">
          <NavLink to="/" className="shrink-0 focus:outline-none">
            <BrandLogo tone="light" iconSize={34} subtitle="" />
          </NavLink>

          <div className="flex items-center gap-2">
            {user?.city && (
              <span className="hidden items-center gap-1 rounded-full border border-[#E7E1F6] bg-[#F7F4FF] px-2.5 py-1 text-[11px] font-semibold text-[#29243D] sm:inline-flex">
                <MapPin className="h-3 w-3 text-[#FF875E]" />
                {user.city}
              </span>
            )}
            <button
              type="button"
              onClick={handleLogout}
              aria-label="Sign out"
              className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#E7E1F6] bg-white text-[#585075] transition hover:bg-[#FFF0E8] hover:text-[#B94D27]"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1360px] flex-1 px-4 py-4 pb-24 sm:px-6 sm:py-6 lg:pb-6">
          {children}
        </main>

        {/* Mobile Bottom Tab Bar */}
        <nav
          className="fixed inset-x-0 bottom-0 z-30 flex items-center justify-around border-t border-[#E7E1F6] bg-white/95 px-2 py-2 backdrop-blur lg:hidden"
          aria-label="Mobile navigation"
        >
          {NAV_ITEMS.map(({ to, shortLabel, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex flex-col items-center gap-1 rounded-2xl px-4 py-1.5 text-[10px] font-bold transition ${
                  isActive ? "bg-[#EFEAFF] text-[#7055C7]" : "text-[#7A7197]"
                }`
              }
            >
              <Icon className="h-4 w-4" />
              <span>{shortLabel}</span>
            </NavLink>
          ))}
        </nav>
      </div>
    </div>
  );
}
