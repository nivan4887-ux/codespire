import { useCallback, useEffect, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  Bell,
  CheckCheck,
  CheckSquare,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Send,
  Settings,
  User,
  X,
} from 'lucide-react';
import { Logo } from '../components/Logo';
import { useAuth } from '../context/AuthContext';
import {
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from '../services/api';
import type { NotificationItem } from '../types/api';
import { computeProfileCompletion, formatRelativeDate, getFirstName } from '../utils/format';

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/jobs', label: 'Find Jobs', icon: Search },
  { to: '/resume', label: 'My Resume', icon: FileText },
  { to: '/approvals', label: 'Approvals', icon: CheckSquare },
  { to: '/applications', label: 'Applications', icon: Send },
  { to: '/profile', label: 'Profile', icon: User },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function AppLayout() {
  const { user, profile, resumes, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);

  const loadNotifications = useCallback(async () => {
    try {
      const res = await fetchNotifications();
      setNotifications(res.items);
      setUnreadCount(res.unread_count);
    } catch {
      // ignore transient poll errors
    }
  }, []);

  useEffect(() => {
    loadNotifications();
    const timer = window.setInterval(loadNotifications, 60000);
    return () => window.clearInterval(timer);
  }, [loadNotifications]);

  const handleOpenNotif = () => {
    setNotifOpen((prev) => {
      if (!prev) loadNotifications();
      return !prev;
    });
  };

  const handleMarkRead = async (item: NotificationItem) => {
    if (!item.read) {
      await markNotificationRead(item.id).catch(() => undefined);
      setNotifications((prev) => prev.map((n) => (n.id === item.id ? { ...n, read: true } : n)));
      setUnreadCount((c) => Math.max(0, c - 1));
    }
    setNotifOpen(false);
    if (item.application_id) navigate('/applications');
    else if (item.job_id) navigate(`/jobs/${item.job_id}`);
  };

  const handleMarkAllRead = async () => {
    await markAllNotificationsRead().catch(() => undefined);
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
    setUnreadCount(0);
  };

  const completion = computeProfileCompletion(profile, resumes.length);
  const firstName = getFirstName(profile?.full_name || user?.name);
  const initials = (profile?.full_name || user?.name || 'U')
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0])
    .join('')
    .toUpperCase();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const renderSidebarLinks = (onNavigate?: () => void) => (
    <nav className="flex flex-1 flex-col gap-1 px-3 py-4" aria-label="Main navigation">
      {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          onClick={onNavigate}
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-[12px] px-3 py-2.5 text-sm font-medium transition-colors ${
              isActive
                ? 'bg-primary text-white'
                : 'text-muted hover:bg-subtle hover:text-ink'
            }`
          }
        >
          <Icon className="h-[18px] w-[18px] shrink-0" strokeWidth={1.8} />
          <span>{label}</span>
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="min-h-screen bg-canvas text-ink">
      {/* Desktop Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[240px] flex-col border-r border-line bg-surface lg:flex">
        <div className="flex h-16 items-center border-b border-line px-5">
          <Logo to="/dashboard" />
        </div>
        {renderSidebarLinks()}

        <div className="border-t border-line p-4">
          <div className="rounded-[12px] border border-line bg-subtle/80 p-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-ink">Profile strength</span>
              <span className="font-semibold tabular text-ink">{completion}%</span>
            </div>
            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-line">
              <div
                className="h-full rounded-full bg-primary transition-all duration-300"
                style={{ width: `${completion}%` }}
              />
            </div>
            {completion < 100 && (
              <button
                type="button"
                onClick={() => navigate('/profile')}
                className="mt-2 text-[11px] font-medium text-accent hover:underline"
              >
                Complete profile
              </button>
            )}
          </div>

          <button
            type="button"
            onClick={handleLogout}
            className="mt-3 flex w-full items-center gap-2.5 rounded-[10px] px-3 py-2 text-sm font-medium text-muted transition-colors hover:bg-subtle hover:text-ink"
          >
            <LogOut className="h-4 w-4" />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-ink/25 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <div className="relative z-10 flex w-[264px] flex-col bg-surface shadow-popover">
            <div className="flex h-16 items-center justify-between border-b border-line px-5">
              <Logo to="/dashboard" />
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="rounded-lg p-1.5 text-muted hover:bg-subtle hover:text-ink"
                aria-label="Close navigation"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {renderSidebarLinks(() => setMobileOpen(false))}
            <div className="border-t border-line p-4">
              <button
                type="button"
                onClick={handleLogout}
                className="flex w-full items-center gap-2.5 rounded-[10px] px-3 py-2 text-sm font-medium text-muted hover:bg-subtle hover:text-ink"
              >
                <LogOut className="h-4 w-4" />
                <span>Sign out</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-h-screen flex-col lg:pl-[240px]">
        {/* Top Bar */}
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-line bg-surface/95 px-4 backdrop-blur-sm sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-[10px] border border-line p-2 text-ink hover:bg-subtle lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="lg:hidden">
              <Logo to="/dashboard" />
            </div>
            <p className="hidden text-xs font-medium text-muted lg:block">
              Find the right opportunity. Let AI handle the preparation. Stay in control.
            </p>
          </div>

          <div className="relative flex items-center gap-2.5">
            <button
              type="button"
              onClick={handleOpenNotif}
              className="relative flex h-9 w-9 items-center justify-center rounded-[10px] border border-line bg-surface text-muted transition-colors hover:bg-subtle hover:text-ink"
              aria-label="Open notifications"
              title="Notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-accent px-1 text-[10px] font-semibold text-white">
                  {unreadCount > 9 ? '9+' : unreadCount}
                </span>
              )}
            </button>

            {notifOpen && (
              <div className="absolute right-0 top-12 z-40 w-[330px] max-w-[calc(100vw-2rem)] rounded-card border border-line bg-surface shadow-popover">
                <div className="flex items-center justify-between border-b border-line px-4 py-3">
                  <span className="text-xs font-semibold text-ink">Notifications</span>
                  {unreadCount > 0 && (
                    <button
                      type="button"
                      onClick={handleMarkAllRead}
                      className="inline-flex items-center gap-1 text-[11px] font-medium text-accent hover:underline"
                    >
                      <CheckCheck className="h-3 w-3" />
                      Mark all read
                    </button>
                  )}
                </div>
                <div className="max-h-80 overflow-y-auto divide-y divide-line">
                  {notifications.length === 0 ? (
                    <p className="px-4 py-8 text-center text-xs text-muted">
                      No notifications yet. New high-priority matches and action alerts appear here.
                    </p>
                  ) : (
                    notifications.slice(0, 10).map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => handleMarkRead(item)}
                        className={`block w-full px-4 py-3 text-left transition-colors hover:bg-subtle ${
                          item.read ? 'bg-surface' : 'bg-accent-soft/40'
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <p className="text-xs font-medium text-ink">{item.title}</p>
                          <span className="shrink-0 text-[10px] text-muted">
                            {formatRelativeDate(item.created_at)}
                          </span>
                        </div>
                        <p className="mt-1 line-clamp-2 text-[11px] text-muted">{item.message}</p>
                      </button>
                    ))
                  )}
                </div>
              </div>
            )}
            <button
              type="button"
              onClick={() => navigate('/profile')}
              className="flex items-center gap-2.5 rounded-full border border-line bg-surface p-1 transition-colors hover:bg-subtle sm:pr-3"
              aria-label="Open profile"
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-primary text-[11px] font-semibold text-white">
                {initials}
              </span>
              <span className="hidden text-xs font-medium text-ink sm:inline">
                {firstName}
              </span>
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1280px] flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
