import { useEffect, useState, type ReactNode } from "react";
import { NavLink, useLocation } from "react-router-dom";
import {
  CalendarClock,
  CheckSquare,
  FolderKanban,
  GraduationCap,
  History,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  Music,
  Plug,
  Settings,
  ShieldCheck,
  X,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useWorkspace } from "../../context/WorkspaceContext";
import { SmileyMark } from "./SmileyMark";

interface NavItem {
  label: string;
  to: string;
  icon: typeof LayoutDashboard;
  showPendingApprovals?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { label: "Overview", to: "/", icon: LayoutDashboard },
  { label: "Projects", to: "/projects", icon: FolderKanban },
  { label: "Tasks", to: "/tasks", icon: CheckSquare },
  { label: "Schedule", to: "/schedule", icon: CalendarClock },
  { label: "Communications", to: "/communications", icon: Mail },
  { label: "Approvals", to: "/approvals", icon: ShieldCheck, showPendingApprovals: true },
  { label: "Tutor & Drive", to: "/tutor", icon: GraduationCap },
  { label: "Media & Queue", to: "/media", icon: Music },
  { label: "Integrations", to: "/integrations", icon: Plug },
  { label: "Activity", to: "/activity", icon: History },
  { label: "Settings", to: "/settings", icon: Settings },
];

export function AppShell({ children }: { children: ReactNode }) {
  const { user, signOut } = useAuth();
  const { pendingApprovalsCount, isLiveBackend } = useWorkspace();
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const navContent = (
    <div className="flex h-full flex-col justify-between px-4 py-6">
      <div>
        <div className="flex items-center gap-2.5 px-2 pb-6 border-b border-rule">
          <SmileyMark className="h-6 w-6 text-forest" />
          <div>
            <div className="font-editorial text-xl font-medium leading-none text-ink">Smiley</div>
            <div className="mt-1 text-[11px] uppercase tracking-[0.12em] text-ash">
              Chief of Staff
            </div>
          </div>
        </div>

        <nav aria-label="Primary" className="mt-5 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  [
                    "group flex items-center justify-between rounded-md px-2.5 py-2 text-[13.5px] font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-forest/40",
                    isActive
                      ? "bg-surface text-ink border border-rule shadow-[0_1px_2px_rgba(20,21,20,0.04)]"
                      : "text-graphite hover:bg-stone/70 hover:text-ink border border-transparent",
                  ].join(" ")
                }
              >
                {({ isActive }) => (
                  <>
                    <span className="flex items-center gap-2.5">
                      <Icon
                        className={[
                          "h-4 w-4 transition-colors",
                          isActive ? "text-forest" : "text-ash group-hover:text-ink",
                        ].join(" ")}
                        strokeWidth={1.75}
                      />
                      <span>{item.label}</span>
                    </span>
                    {item.showPendingApprovals && isLiveBackend && pendingApprovalsCount > 0 ? (
                      <span
                        className="tabular-nums rounded px-1.5 py-0.5 text-[11px] font-medium bg-ochre-tint text-ochre"
                        title={`${pendingApprovalsCount} pending`}
                      >
                        {pendingApprovalsCount}
                      </span>
                    ) : null}
                  </>
                )}
              </NavLink>
            );
          })}
        </nav>
      </div>

      <div className="border-t border-rule pt-4">
        <div className="px-2 pb-3">
          <div className="text-[11px] uppercase tracking-[0.1em] text-ash">Signed in</div>
          <div className="mt-0.5 truncate text-xs font-medium text-ink" title={user?.email ?? ""}>
            {user?.email ?? "Authenticated User"}
          </div>
        </div>
        <button
          type="button"
          onClick={() => void signOut()}
          className="flex w-full items-center gap-2 rounded-md px-2.5 py-2 text-xs font-medium text-graphite transition-colors hover:bg-stone hover:text-ink focus:outline-none focus-visible:ring-2 focus-visible:ring-forest/40"
        >
          <LogOut className="h-3.5 w-3.5 text-ash" strokeWidth={1.75} />
          <span>Sign out</span>
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-paper text-ink flex flex-col lg:flex-row">
      {/* Mobile / Tablet Top Bar */}
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-rule bg-paper/95 backdrop-blur-sm px-4 py-3 lg:hidden">
        <div className="flex items-center gap-2">
          <SmileyMark className="h-5 w-5 text-forest" />
          <span className="font-editorial text-lg font-medium text-ink">Smiley</span>
        </div>
        <button
          type="button"
          onClick={() => setMobileOpen((prev) => !prev)}
          aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
          aria-expanded={mobileOpen}
          className="rounded-md border border-rule bg-surface p-1.5 text-ink hover:bg-stone focus:outline-none focus-visible:ring-2 focus-visible:ring-forest/40"
        >
          {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
        </button>
      </header>

      {/* Mobile Drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-ink/25"
            aria-hidden="true"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-50 w-64 max-w-[80vw] border-r border-rule bg-paper">
            {navContent}
          </aside>
        </div>
      ) : null}

      {/* Desktop Left Rail */}
      <aside className="hidden lg:block lg:w-[228px] lg:shrink-0 lg:border-r lg:border-rule lg:bg-paper lg:sticky lg:top-0 lg:h-screen">
        {navContent}
      </aside>

      {/* Main Content */}
      <main className="flex-1 min-w-0">
        <div className="mx-auto max-w-[1280px] px-4 py-6 sm:px-8 sm:py-8">{children}</div>
      </main>
    </div>
  );
}
