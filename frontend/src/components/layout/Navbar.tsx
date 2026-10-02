import { Menu, UserRound, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink } from "react-router-dom";

import { Logo } from "./Logo";
import { cn } from "@/lib/cn";
import { getCurrentUser } from "@/lib/api";
import type { PublicUser } from "@/lib/types";

const NAV_ITEMS = [
  { to: "/features", label: "功能", end: false },
  { to: "/download", label: "使用", end: false },
  { to: "/guide", label: "教程", end: false },
  { to: "/faq", label: "常见问题", end: false },
  { to: "/plans", label: "定价", end: false },
];
const CTA_LINKS = [
  { to: "/download", label: "免费开始", primary: false },
  { to: "/plans", label: "升级会员", primary: true },
];

export function Navbar() {
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [user, setUser] = useState<PublicUser | null>(null);
  useEffect(() => {
    getCurrentUser()
      .then((result) => setUser(result.user))
      .catch(() => setUser(null));
  }, []);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  useEffect(() => {
    if (!open) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, [open]);
  const accountLink = user
    ? { to: "/account", label: user.username }
    : { to: "/login", label: "登录" };
  const adminLink =
    user?.role === "admin" ? { to: "/admin", label: "管理后台" } : null;
  return (
    <header
      className={cn(
        "sticky top-0 z-40 border-b border-border bg-surface/95 backdrop-blur transition-shadow duration-200",
        scrolled && "shadow-sm",
      )}
    >
      <nav className="flex h-14 w-full items-center justify-between px-4 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-2.5 sm:gap-3">
          <Logo />
          <span className="hidden rounded-full bg-elevated px-2.5 py-1 text-xs text-muted sm:inline">
            视频工作台
          </span>
        </div>
        <div className="hidden items-center gap-1 md:flex">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                cn(
                  "rounded-full px-3.5 py-2 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-elevated text-brand"
                    : "text-secondary hover:bg-elevated hover:text-primary",
                )
              }
            >
              {item.label}
            </NavLink>
          ))}
        </div>
        <div className="hidden items-center gap-2 md:flex">
          {adminLink && (
            <Link
              to={adminLink.to}
              className="rounded-full px-3.5 py-2 text-sm font-semibold text-brand hover:bg-elevated"
            >
              {adminLink.label}
            </Link>
          )}
          <Link
            to={accountLink.to}
            className="inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-sm font-semibold text-secondary hover:bg-elevated hover:text-primary"
          >
            <UserRound className="size-4" />
            {accountLink.label}
          </Link>
          {CTA_LINKS.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              className={cn(
                "rounded-full px-3.5 py-2 text-sm font-semibold transition-colors",
                item.primary
                  ? "bg-primary text-surface hover:bg-brand"
                  : "text-secondary hover:bg-elevated hover:text-primary",
              )}
            >
              {item.label}
            </Link>
          ))}
        </div>
        <button
          type="button"
          className="flex size-9 items-center justify-center rounded-full text-secondary hover:bg-elevated hover:text-primary md:hidden"
          onClick={() => setOpen((value) => !value)}
          aria-label={open ? "关闭菜单" : "打开菜单"}
          aria-expanded={open}
        >
          {open ? <X className="size-5" /> : <Menu className="size-5" />}
        </button>
      </nav>
      <div
        className={cn(
          "overflow-hidden border-t border-border bg-surface transition-[max-height] duration-200 md:hidden",
          open ? "max-h-96" : "max-h-0 border-t-0",
        )}
      >
        <div className="flex flex-col gap-1 px-4 py-3">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                cn(
                  "rounded-xl px-3 py-2.5 text-base",
                  isActive
                    ? "bg-elevated text-brand"
                    : "text-secondary hover:bg-elevated",
                )
              }
            >
              {item.label}
            </NavLink>
          ))}
          {adminLink && (
            <NavLink
              to={adminLink.to}
              onClick={() => setOpen(false)}
              className="rounded-xl px-3 py-2.5 text-base text-brand hover:bg-elevated"
            >
              {adminLink.label}
            </NavLink>
          )}
          <NavLink
            to={accountLink.to}
            onClick={() => setOpen(false)}
            className="rounded-xl px-3 py-2.5 text-base text-secondary hover:bg-elevated"
          >
            {accountLink.label}
          </NavLink>
          <div className="mt-2 grid grid-cols-2 gap-2 border-t border-border pt-3">
            {CTA_LINKS.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                onClick={() => setOpen(false)}
                className={cn(
                  "rounded-xl px-3 py-2.5 text-center text-sm font-semibold",
                  item.primary
                    ? "bg-primary text-surface"
                    : "bg-elevated text-primary",
                )}
              >
                {item.label}
              </Link>
            ))}
          </div>
        </div>
      </div>
    </header>
  );
}
