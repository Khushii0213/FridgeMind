import { lazy, Suspense, useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { Link, NavLink, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom';
import {
  Apple,
  Bell,
  CalendarClock,
  ChartNoAxesCombined,
  ChefHat,
  ChevronDown,
  ChevronRight,
  CircleUserRound,
  Columns3,
  History,
  LayoutDashboard,
  Leaf,
  LogOut,
  Menu,
  Refrigerator,
  ScanLine,
  Settings,
  ShoppingBasket,
  ShoppingCart,
  Store,
  X,
  type LucideIcon,
} from 'lucide-react';
import { api, useData, useInvalidate } from './lib/api';
import { useAuth } from './lib/auth';
import { Badge, Button, Empty, ErrorBox, Field, Loading } from './components/ui';
import { Dashboard } from './Dashboard';
import './pages/features.css';

const FridgePage = lazy(() =>
  import('./pages/fridge').then((module) => ({ default: module.FridgePage })),
);
const FreshnessPage = lazy(() =>
  import('./pages/freshness').then((module) => ({ default: module.FreshnessPage })),
);
const RecipesPage = lazy(() =>
  import('./pages/kitchen').then((module) => ({ default: module.RecipesPage })),
);
const RestockPage = lazy(() =>
  import('./pages/kitchen').then((module) => ({ default: module.RestockPage })),
);
const ScanHistoryPage = lazy(() =>
  import('./pages/scans').then((module) => ({ default: module.ScanHistoryPage })),
);
const SpacePage = lazy(() => import('./pages/scans').then((module) => ({ default: module.SpacePage })));
const MarketPage = lazy(() =>
  import('./pages/market').then((module) => ({ default: module.MarketPage })),
);
const CartPage = lazy(() => import('./pages/cart').then((module) => ({ default: module.CartPage })));
const VendorPage = lazy(() =>
  import('./pages/vendor').then((module) => ({ default: module.VendorPage })),
);
const SettingsPage = lazy(() =>
  import('./WorkspacePages').then((module) => ({ default: module.SettingsPage })),
);
const Insights = lazy(() => import('./WorkspacePages').then((module) => ({ default: module.Insights })));

type Destination = { to: string; label: string; icon: LucideIcon };
const kitchen: Destination[] = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/fridge', label: 'My Fridge', icon: Refrigerator },
  { to: '/freshness', label: 'Freshness Tracker', icon: CalendarClock },
  { to: '/recipes', label: 'Recipe Studio', icon: ChefHat },
  { to: '/history', label: 'Scan History', icon: History },
  { to: '/space', label: 'Space Optimizer', icon: Columns3 },
];
const shopping: Destination[] = [
  { to: '/marketplace', label: 'Marketplace', icon: Store },
  { to: '/cart', label: 'Shopping Cart', icon: ShoppingCart },
  { to: '/restock', label: 'Restock List', icon: ShoppingBasket },
];
const household: Destination[] = [
  { to: '/insights', label: 'Consumption Insights', icon: ChartNoAxesCombined },
  { to: '/settings', label: 'Settings', icon: Settings },
];
const vendor: Destination[] = [{ to: '/vendor', label: 'Vendor Dashboard', icon: Store }, household[1]];

function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <span className="brand">
      <img src="/fridgemind-icon.svg" width="39" height="39" alt="" />
      {!compact && (
        <span>
          Fridge<span>Mind</span>
        </span>
      )}
    </span>
  );
}

function initials(name: string) {
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word[0])
    .join('')
    .toUpperCase();
}

function LoginPage() {
  const { user, login, register } = useAuth();
  const [registering, setRegistering] = useState(false);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<unknown>(null);
  if (user) return <Navigate to={user.role === 'vendor' ? '/vendor' : '/'} replace />;
  async function run(action: () => Promise<void>) {
    setWorking(true);
    setError(null);
    try {
      await action();
    } catch (issue) {
      setError(issue);
    } finally {
      setWorking(false);
    }
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const email = String(data.get('email'));
    const password = String(data.get('password'));
    void run(() =>
      registering
        ? register(
            String(data.get('name')),
            email,
            password,
            data.get('role') === 'vendor' ? 'vendor' : 'customer',
          )
        : login(email, password),
    );
  }
  return (
    <main className="auth-page">
      <div className="auth-photo">
        <div>
          <Brand />
          <h1>
            Your kitchen.
            <br />
            Your rhythm.
            <br />
            Smarter choices.
          </h1>
          <p>Less waste. More possibilities.</p>
        </div>
      </div>
      <div className="auth-workspace">
        <div className="auth-content">
          <div className="mobile-brand">
            <Brand />
          </div>
          <h2>{registering ? 'Create your account' : 'Welcome to FridgeMind'}</h2>
          <p className="muted">
            {registering
              ? 'Set up your household or vendor workspace.'
              : 'See what’s in your fridge and decide what to use next.'}
          </p>
          <ErrorBox error={error} />
          <form className="stack" onSubmit={submit}>
            {registering && (
              <Field label="Name">
                <input name="name" autoComplete="name" required />
              </Field>
            )}
            <Field label="Email address">
              <input type="email" name="email" autoComplete="email" required />
            </Field>
            <Field label="Password" hint={registering ? 'Use at least 8 characters.' : undefined}>
              <input
                type="password"
                name="password"
                autoComplete={registering ? 'new-password' : 'current-password'}
                minLength={registering ? 8 : undefined}
                required
              />
            </Field>
            {registering && (
              <Field label="Account type">
                <select name="role">
                  <option value="customer">Household</option>
                  <option value="vendor">Grocery vendor</option>
                </select>
              </Field>
            )}
            <Button type="submit" disabled={working}>
              {working ? 'Working…' : registering ? 'Create account' : 'Sign in'}
              <ChevronRight size={17} />
            </Button>
          </form>
          <button
            className="text-button auth-toggle"
            onClick={() => {
              setRegistering(!registering);
              setError(null);
            }}
          >
            {registering ? 'Already have an account? Sign in' : 'New to FridgeMind? Create an account'}
          </button>
          <div className="auth-demo">
            <strong>Explore the demo</strong>
            <p>Browse sample inventory, scans, recipes, and simulated orders.</p>
            <div className="toolbar">
              <Button
                variant="secondary"
                size="sm"
                disabled={working}
                onClick={() => void run(() => login('demo@fridgemind.local', 'FridgeMindDemo!'))}
              >
                Household demo
              </Button>
              <Button
                variant="ghost"
                size="sm"
                disabled={working}
                onClick={() => void run(() => login('vendor@fridgemind.local', 'FridgeMindDemo!'))}
              >
                Vendor demo
              </Button>
            </div>
          </div>
        </div>
      </div>
    </main>
  );
}

function NavigationGroup({
  label,
  items,
  onNavigate,
}: {
  label: string;
  items: Destination[];
  onNavigate?: () => void;
}) {
  return (
    <div className="nav-group">
      <div className="nav-caption">{label}</div>
      {items.map(({ to, label: title, icon: Icon }) => (
        <NavLink key={to} to={to} end={to === '/'} onClick={onNavigate}>
          <Icon size={18} strokeWidth={1.75} />
          <span>{title}</span>
        </NavLink>
      ))}
    </div>
  );
}

type Notification = {
  id: number;
  title?: string;
  message?: string;
  read?: boolean;
  is_read?: boolean;
  read_at?: string;
  kind?: string;
};
function Workspace() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [menu, setMenu] = useState(false);
  const [popover, setPopover] = useState<'notifications' | 'account' | null>(null);
  const [error, setError] = useState<unknown>();
  const personal = user?.role === 'customer';
  const notices = useData<Notification[] | { items: Notification[] }>(
    personal ? '/notifications' : null,
  );
  const invalidate = useInvalidate();
  const notificationItems = Array.isArray(notices.data) ? notices.data : (notices.data?.items ?? []);
  const isUnread = (n: Notification) => !(n.read ?? n.is_read ?? n.read_at);
  const unread = notificationItems.filter(isUnread).length;
  const active = [...kitchen, ...shopping, ...household, ...vendor].find(
    (item) => item.to === location.pathname,
  );
  useEffect(() => {
    setPopover(null);
    setMenu(false);
    setError(undefined);
    window.scrollTo(0, 0);
  }, [location.pathname]);
  useEffect(() => {
    const escape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setPopover(null);
        setMenu(false);
      }
    };
    window.addEventListener('keydown', escape);
    return () => window.removeEventListener('keydown', escape);
  }, []);
  async function markRead(id: number) {
    try {
      await api(`/notifications/${id}/read`, { method: 'POST' });
      await invalidate();
    } catch (issue) {
      setError(issue);
    }
  }
  function toggle(current: typeof popover) {
    setError(undefined);
    setPopover(popover === current ? null : current);
  }
  if (!user) return <Navigate to="/login" replace />;
  const renderNav = (close?: () => void) =>
    personal ? (
      <>
        <NavigationGroup label="Kitchen" items={kitchen} onNavigate={close} />
        <NavigationGroup label="Shopping" items={shopping} onNavigate={close} />
        <NavigationGroup label="Household" items={household} onNavigate={close} />
      </>
    ) : (
      <NavigationGroup label="Vendor workspace" items={vendor} onNavigate={close} />
    );
  const mobile = personal ? [kitchen[0], kitchen[1], shopping[0]] : [vendor[0], household[1]];
  return (
    <div className="workspace">
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>
      <aside className="sidebar">
        <Link to={personal ? '/' : '/vendor'} className="sidebar-brand">
          <Brand />
        </Link>
        <nav aria-label="Main navigation">{renderNav()}</nav>
        <div className="sidebar-bottom">
          <div className="sidebar-motto">
            <Leaf size={17} />
            <span>
              Less waste.
              <br />
              <strong>More possibilities.</strong>
            </span>
          </div>
          <Link className="sidebar-account" to="/settings">
            <span className="avatar">{initials(user.name)}</span>
            <span>
              <strong>{user.name}</strong>
              <small>{user.household_name ?? 'Vendor account'}</small>
            </span>
            <ChevronRight size={16} />
          </Link>
        </div>
      </aside>
      <div className="work-column">
        <header className="topbar">
          <div className="breadcrumbs">
            <Link to={personal ? '/' : '/vendor'} aria-label="FridgeMind home">
              <span className="desktop-crumb">{personal ? 'My kitchen' : 'Vendor workspace'}</span>
              <span className="mobile-brand">
                <Brand />
              </span>
            </Link>
            <ChevronRight size={14} className="desktop-crumb" />
            <strong className="desktop-crumb">{active?.label ?? 'Workspace'}</strong>
          </div>
          <div className="topbar-actions">
            {personal && (
              <>
                <Link className="button button-primary button-sm top-scan" to="/fridge?scan=1">
                  <ScanLine size={17} /> New scan
                </Link>
                <button
                  className="icon-button notifications-trigger"
                  aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}
                  aria-expanded={popover === 'notifications'}
                  onClick={() => toggle('notifications')}
                >
                  <Bell size={20} />
                  {unread > 0 && <span />}
                </button>
              </>
            )}
            <button
              className="account-trigger"
              aria-label="Account menu"
              aria-expanded={popover === 'account'}
              onClick={() => toggle('account')}
            >
              <span className="avatar">{initials(user.name)}</span>
              <ChevronDown size={14} />
            </button>
            {popover && (
              <div className="top-popover">
                <ErrorBox error={error} />
                {popover === 'notifications' ? (
                  <>
                    <div className="popover-heading">
                      <strong>Notifications</strong>
                      {unread > 0 && <Badge tone="warning">{unread} unread</Badge>}
                    </div>
                    {notices.isError ? (
                      <ErrorBox error={notices.error} />
                    ) : notices.isPending ? (
                      <Loading />
                    ) : notificationItems.length === 0 ? (
                      <Empty
                        title="You’re all caught up"
                        description="Freshness and stock alerts will appear here."
                        icon={<Bell size={21} />}
                      />
                    ) : (
                      notificationItems.slice(0, 8).map((notice) => (
                        <div className="notification-row" key={notice.id}>
                          <div>
                            <strong>{notice.title ?? 'Kitchen alert'}</strong>
                            <p>{notice.message}</p>
                          </div>
                          {isUnread(notice) && (
                            <button onClick={() => void markRead(notice.id)} className="text-button">
                              Mark read
                            </button>
                          )}
                        </div>
                      ))
                    )}
                  </>
                ) : (
                  <>
                    <div className="popover-heading">
                      <div>
                        <strong>{user.name}</strong>
                        <p>{user.email}</p>
                      </div>
                    </div>
                    <Link className="popover-link" to="/settings">
                      <CircleUserRound size={17} /> Account settings
                    </Link>
                    <button className="popover-link" onClick={() => void logout().catch(setError)}>
                      <LogOut size={17} /> Sign out
                    </button>
                  </>
                )}
              </div>
            )}
          </div>
        </header>
        <main id="main-content" className="main-content" tabIndex={-1}>
          <Suspense fallback={<Loading label="Opening page…" />}>
            <Outlet />
          </Suspense>
        </main>
      </div>
      <nav className="bottom-nav" aria-label="Mobile navigation">
        {mobile.map(({ icon: Icon, label, to }) => (
          <NavLink key={to} to={to} end={to === '/'}>
            <Icon size={20} />
            <span>{label === 'Marketplace' ? 'Shop' : label}</span>
          </NavLink>
        ))}
        {personal && (
          <Link className="nav-scan" to="/fridge?scan=1">
            <span>
              <ScanLine size={23} />
            </span>
            Scan
          </Link>
        )}
        <button aria-expanded={menu} onClick={() => setMenu(!menu)}>
          <Menu size={21} />
          More
        </button>
      </nav>
      {menu && (
        <div className="mobile-overlay" onClick={() => setMenu(false)}>
          <div
            className="mobile-menu"
            role="dialog"
            aria-modal="true"
            aria-label="Navigation"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="popover-heading">
              <Brand compact />
              <button
                aria-label="Close navigation"
                className="icon-button"
                onClick={() => setMenu(false)}
              >
                <X size={21} />
              </button>
            </div>
            <nav>{renderNav(() => setMenu(false))}</nav>
            <button className="popover-link" onClick={() => void logout().catch(setError)}>
              <LogOut size={17} /> Sign out
            </button>
            <ErrorBox error={error} />
          </div>
        </div>
      )}
    </div>
  );
}

function Customer({ children }: { children: ReactNode }) {
  return useAuth().user?.role === 'vendor' ? <Navigate to="/vendor" replace /> : <>{children}</>;
}
function Vendor({ children }: { children: ReactNode }) {
  return useAuth().user?.role === 'vendor' ? <>{children}</> : <Navigate to="/" replace />;
}
function Missing() {
  return (
    <Empty
      title="This page couldn’t be found"
      icon={<Apple size={29} />}
      action={
        <Link className="button button-primary" to="/">
          Go to overview
        </Link>
      }
    />
  );
}

export function App() {
  const { busy } = useAuth();
  if (busy)
    return (
      <div className="app-boot">
        <Brand />
        <Loading label="Opening your workspace…" />
      </div>
    );
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<Workspace />}>
        <Route
          index
          element={
            <Customer>
              <Dashboard />
            </Customer>
          }
        />
        <Route
          path="fridge"
          element={
            <Customer>
              <FridgePage />
            </Customer>
          }
        />
        <Route
          path="freshness"
          element={
            <Customer>
              <FreshnessPage />
            </Customer>
          }
        />
        <Route
          path="recipes"
          element={
            <Customer>
              <RecipesPage />
            </Customer>
          }
        />
        <Route
          path="marketplace"
          element={
            <Customer>
              <MarketPage />
            </Customer>
          }
        />
        <Route
          path="cart"
          element={
            <Customer>
              <CartPage />
            </Customer>
          }
        />
        <Route
          path="restock"
          element={
            <Customer>
              <RestockPage />
            </Customer>
          }
        />
        <Route
          path="space"
          element={
            <Customer>
              <SpacePage />
            </Customer>
          }
        />
        <Route
          path="insights"
          element={
            <Customer>
              <Insights />
            </Customer>
          }
        />
        <Route
          path="history"
          element={
            <Customer>
              <ScanHistoryPage />
            </Customer>
          }
        />
        <Route path="settings" element={<SettingsPage />} />
        <Route
          path="vendor"
          element={
            <Vendor>
              <VendorPage />
            </Vendor>
          }
        />
        <Route path="*" element={<Missing />} />
      </Route>
    </Routes>
  );
}
