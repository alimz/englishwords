import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BookOpen,
  ChartNoAxesCombined,
  House,
  LibraryBig,
  LogOut,
  Magnet,
  PanelTop,
  Settings,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, Navigate, NavLink, Outlet, useLocation } from "react-router";
import { api } from "../api/client";
import { Button } from "../components/ui/button";
import { ErrorState, Loading, ToastViewport } from "../components/feedback";
import { forgetSession, sessionOptions } from "./queries";

const navigation = [
  { to: "/", label: "Overview", mobile: "Home", icon: House },
  { to: "/books", label: "Books & units", mobile: "Books", icon: LibraryBig },
  { to: "/vocabulary", label: "Vocabulary", mobile: "Words", icon: Magnet },
  { to: "/study", label: "Study", mobile: "Study", icon: PanelTop },
  {
    to: "/progress",
    label: "Progress",
    mobile: "Progress",
    icon: ChartNoAxesCombined,
  },
  { to: "/settings", label: "Settings", mobile: "Settings", icon: Settings },
];

export function Brand() {
  return (
    <Link className="brand" to="/" aria-label="English Words home">
      <span className="brand-icon">
        <BookOpen size={22} strokeWidth={2} aria-hidden />
      </span>
      <span>
        English Words <small>4000 essential words</small>
      </span>
    </Link>
  );
}

export function LogoutButton() {
  const client = useQueryClient();
  const logout = useMutation({
    mutationFn: api.logout,
    onSuccess: () => forgetSession(client),
  });
  return (
    <div>
      <Button
        variant="ghost"
        onClick={() => logout.mutate()}
        disabled={logout.isPending}
      >
        <LogOut size={17} aria-hidden />{" "}
        {logout.isPending ? "Logging out…" : "Log out"}
      </Button>
      {logout.isError && <ErrorState error={logout.error} />}
    </div>
  );
}

function OfflineBanner() {
  const [online, setOnline] = useState(() => navigator.onLine);
  useEffect(() => {
    const sync = () => setOnline(navigator.onLine);
    window.addEventListener("online", sync);
    window.addEventListener("offline", sync);
    return () => {
      window.removeEventListener("online", sync);
      window.removeEventListener("offline", sync);
    };
  }, []);
  return online ? null : (
    <p className="offline-banner" role="status">
      You’re offline. Reconnect to load or save changes.
    </p>
  );
}

export function AppLayout() {
  const location = useLocation();
  const main = useRef<HTMLElement>(null);
  const lastPath = useRef(location.pathname);
  const session = useQuery(sessionOptions);

  useEffect(() => {
    if (lastPath.current !== location.pathname) main.current?.focus();
    lastPath.current = location.pathname;
  }, [location.pathname]);

  if (session.isPending)
    return (
      <div className="initial-state">
        <Loading label="Restoring your session" />
      </div>
    );
  if (session.isError)
    return (
      <div className="initial-state">
        <ErrorState
          error={session.error}
          retry={() => void session.refetch()}
        />
      </div>
    );
  if (!session.data) return <Navigate to="/login" replace />;

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <aside className="app-sidebar">
        <Brand />
        <nav className="app-navigation" aria-label="Main navigation">
          {navigation.map(({ to, label, mobile, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === "/"} aria-label={label}>
              <Icon size={20} aria-hidden />
              <span className="desktop-nav-label">{label}</span>
              <span className="mobile-nav-label" aria-hidden>
                {mobile}
              </span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-account">
          <div className="account-name">
            <span className="avatar" aria-hidden>
              {session.data.fullname.slice(0, 1).toUpperCase()}
            </span>
            <bdi>{session.data.fullname}</bdi>
          </div>
          <LogoutButton />
        </div>
      </aside>
      <main id="main-content" ref={main} tabIndex={-1} className="app-main">
        <OfflineBanner />
        <Outlet />
        <ToastViewport />
      </main>
    </div>
  );
}
