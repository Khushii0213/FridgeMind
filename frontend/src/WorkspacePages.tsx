import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  BrainCircuit,
  ChartColumn,
  CircleHelp,
  Leaf,
  LogOut,
  RefreshCw,
  Settings2,
  ShieldCheck,
  UserRound,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api, useData, useInvalidate } from './lib/api';
import { useAuth, type User } from './lib/auth';
import { Button, Card, Empty, ErrorBox, Field, Loading, PageHeader } from './components/ui';
import { money } from './Dashboard';

type Row = { name: string; value: number };
type Analytics = Record<
  'spending' | 'consumption' | 'categories' | 'restocking' | 'freshness' | 'waste' | 'vendors',
  Row[]
> & { totals: Record<string, number>; most_used?: Row[]; least_used?: Row[]; average_daily?: Row[] };
const colors = ['#687957', '#c48b67', '#a6a58a', '#65869b', '#b85f4c', '#d29a43', '#414a36'];

function ChartCard({
  title,
  description,
  data,
  type = 'bar',
  currency,
}: {
  title: string;
  description: string;
  data?: Row[];
  type?: 'bar' | 'pie';
  currency?: string;
}) {
  const records = data?.filter((row) => typeof row.value === 'number') ?? [];
  const format = (value: number) =>
    currency ? money(value, currency) : Number(value.toFixed(2)).toLocaleString();
  return (
    <Card className="chart-card">
      <h2>{title}</h2>
      <p className="muted">{description}</p>
      {records.length && records.some((item) => item.value > 0) ? (
        <>
          <div
            className="chart-box"
            role="img"
            aria-label={`${title}. ${records.map((row) => `${row.name} ${format(row.value)}`).join(', ')}`}
          >
            <ResponsiveContainer width="100%" height="100%">
              {type === 'pie' ? (
                <PieChart>
                  <Pie
                    data={records}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={48}
                    outerRadius={76}
                    paddingAngle={3}
                  >
                    {records.map((row, index) => (
                      <Cell key={row.name} fill={colors[index % colors.length]} />
                    ))}
                  </Pie>
                  <Tooltip formatter={format} />
                </PieChart>
              ) : (
                <BarChart
                  data={records.slice(0, 14)}
                  margin={{ top: 7, left: -20, right: 8, bottom: 11 }}
                >
                  <CartesianGrid stroke="#e9e4d9" vertical={false} />
                  <XAxis
                    dataKey="name"
                    tickLine={false}
                    axisLine={false}
                    tick={{ fill: '#6d6b60', fontSize: 11 }}
                  />
                  <YAxis tickLine={false} axisLine={false} tick={{ fill: '#6d6b60', fontSize: 11 }} />
                  <Tooltip formatter={format} cursor={{ fill: '#f2ebdd' }} />
                  <Bar dataKey="value" radius={[5, 5, 0, 0]} maxBarSize={40}>
                    {records.map((row, index) => (
                      <Cell key={row.name} fill={colors[index % colors.length]} />
                    ))}
                  </Bar>
                </BarChart>
              )}
            </ResponsiveContainer>
          </div>
          {type === 'pie' && (
            <div className="chart-legend">
              {records.map((row, index) => (
                <span key={row.name}>
                  <i style={{ background: colors[index % colors.length] }} />
                  {row.name} <strong>{format(row.value)}</strong>
                </span>
              ))}
            </div>
          )}
        </>
      ) : (
        <Empty
          title="No records in this view"
          description="Try a wider date range or add more household activity."
          icon={<ChartColumn size={22} />}
        />
      )}
    </Card>
  );
}

export function Insights() {
  const { user } = useAuth();
  const [filters, setFilters] = useState({ start: '', end: '', product: '' });
  const [draft, setDraft] = useState(filters);
  const [dateError, setDateError] = useState('');
  const params = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  const query = useData<Analytics>(`/analytics?${params}`);
  const currency = 'INR';
  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (draft.start && draft.end && draft.start > draft.end) {
      setDateError('The end date must be on or after the start date.');
      return;
    }
    setDateError('');
    setFilters(draft);
  }
  const data = query.data;
  return (
    <>
      <PageHeader
        title="Consumption Insights"
        description="See how your household shops, uses ingredients, and manages waste."
      />
      <Card className="filter-panel">
        <form onSubmit={apply} className="insight-filters">
          <div className="insight-household">
            <strong>Household</strong>
            <span>{user?.household_name ?? 'Your household'}</span>
          </div>
          <Field label="From">
            <input
              type="date"
              value={draft.start}
              onChange={(e) => setDraft({ ...draft, start: e.target.value })}
            />
          </Field>
          <Field label="To">
            <input
              type="date"
              value={draft.end}
              onChange={(e) => setDraft({ ...draft, end: e.target.value })}
            />
          </Field>
          <Field label="Product">
            <input
              type="search"
              placeholder="All products"
              value={draft.product}
              onChange={(e) => setDraft({ ...draft, product: e.target.value })}
            />
          </Field>
          <div className="toolbar">
            <Button type="submit">Apply</Button>
            <Button
              variant="ghost"
              onClick={() => {
                const empty = { start: '', end: '', product: '' };
                setDraft(empty);
                setFilters(empty);
                setDateError('');
              }}
            >
              Clear
            </Button>
          </div>
        </form>
        <ErrorBox error={dateError} />
      </Card>
      {query.isPending ? (
        <Loading label="Calculating kitchen insights…" />
      ) : query.isError ? (
        <ErrorBox error={query.error} />
      ) : (
        data && (
          <div className="analytics-grid">
            <ChartCard
              title="Monthly grocery spending"
              description="Totals from placed grocery orders"
              data={data.spending}
              currency={currency}
            />
            <ChartCard
              title="Product consumption"
              description="Usage totals recorded by item"
              data={data.consumption}
            />
            <ChartCard
              title="Category distribution"
              description="Inventory product count by category"
              data={data.categories}
              type="pie"
            />
            <ChartCard
              title="Restocking frequency"
              description="Recorded purchase and restock events"
              data={data.restocking}
            />
            <ChartCard
              title="Freshness distribution"
              description="Current inventory by freshness status"
              data={data.freshness}
              type="pie"
            />
            <ChartCard
              title="Food waste"
              description="Recorded waste events by month"
              data={data.waste}
            />
            <ChartCard
              title="Vendor price comparisons"
              description="Listing prices for the selected product or vendor catalog averages"
              data={data.vendors}
              currency={currency}
            />
          </div>
        )
      )}
    </>
  );
}

function SettingsSection({
  title,
  description,
  icon,
  children,
}: {
  title: string;
  description?: string;
  icon: ReactNode;
  children: ReactNode;
}) {
  return (
    <Card className="settings-card">
      <div className="settings-title">
        <span className="stat-icon stat-green">{icon}</span>
        <div>
          <h2>{title}</h2>
          {description && <p>{description}</p>}
        </div>
      </div>
      {children}
    </Card>
  );
}

type Status = Record<string, unknown>;
function modelLabel(value: unknown) {
  if (typeof value === 'string') return value;
  if (typeof value === 'boolean') return value ? 'Available' : 'Unavailable';
  if (value && typeof value === 'object') {
    const config = value as {
      status?: string;
      available?: boolean;
      enabled?: boolean;
      configured?: boolean;
      engine?: string;
      provider?: string;
      model?: string;
      detail?: string;
      message?: string;
      fallback?: string;
      name?: string;
    };
    const state =
      config.status ??
      ((config.available ?? config.enabled ?? config.configured) ? 'Available' : 'Unavailable');
    return [
      state,
      config.provider ?? config.engine ?? config.model ?? config.name,
      config.detail ?? config.message ?? config.fallback,
    ]
      .filter(Boolean)
      .join(' · ');
  }
  return 'Unavailable';
}

function AccountSettings({ user }: { user: User }) {
  const { refresh, logout } = useAuth();
  const invalidate = useInvalidate();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<unknown>();
  const [message, setMessage] = useState('');
  const [confirmReset, setConfirmReset] = useState(false);
  const preferences = user.preferences ?? {};
  const household = useData<any>(user.role === 'customer' ? '/users/me/household' : null);
  const status = useData<Status>(user.role === 'customer' ? '/vision/status' : null);
  const [profile, setProfile] = useState({ name: user.name, household_name: user.household_name ?? '' });
  useEffect(
    () => setProfile({ name: user.name, household_name: user.household_name ?? '' }),
    [user.name, user.household_name],
  );
  const demo = user.email === 'demo@fridgemind.local';

  async function update(action: () => Promise<unknown>, success: string) {
    setSaving(true);
    setError(undefined);
    setMessage('');
    try {
      await action();
      await refresh();
      await invalidate();
      setMessage(success);
    } catch (issue) {
      setError(issue);
    } finally {
      setSaving(false);
    }
  }
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const prefs =
      user.role === 'customer'
        ? {
            ...preferences,
            diet: String(values.get('diet')),
            units: String(values.get('units')),
            currency: String(values.get('currency')),
            timezone: String(values.get('timezone')),
            expiry_notifications: values.has('expiry_notifications'),
            restock_notifications: values.has('restock_notifications'),
            private_scans: values.has('private_scans'),
          }
        : preferences;
    void update(
      () => api('/users/me', { method: 'PATCH', body: { ...profile, preferences: prefs } }),
      'Your settings were saved.',
    );
  }
  const models = status.data;
  return (
    <>
      <PageHeader
        title="Settings"
        description="Manage your profile, household preferences, and kitchen tools."
        actions={
          <Button
            variant="secondary"
            icon={<LogOut size={17} />}
            onClick={() => void logout().catch(setError)}
          >
            Sign out
          </Button>
        }
      />
      <ErrorBox error={error} />
      {message && (
        <div className="notice notice-success" role="status">
          {message}
        </div>
      )}
      <form key={user.household_id ?? user.id} className="settings-grid" onSubmit={save}>
        <SettingsSection
          title="Profile"
          description="Your identity in the workspace"
          icon={<UserRound size={21} />}
        >
          <div className="settings-fields">
            <Field label="Display name">
              <input
                required
                value={profile.name}
                onChange={(e) => setProfile({ ...profile, name: e.target.value })}
              />
            </Field>
            <Field label="Email address">
              <input type="email" value={user.email} readOnly />
            </Field>
            {user.role === 'customer' && (
              <Field label="Household name">
                <input
                  required
                  value={profile.household_name}
                  onChange={(e) => setProfile({ ...profile, household_name: e.target.value })}
                />
              </Field>
            )}
          </div>
          {household.data?.members && (
            <p className="muted">
              {household.data.members.length} household{' '}
              {household.data.members.length === 1 ? 'member' : 'members'}
            </p>
          )}
        </SettingsSection>
        {user.role === 'customer' && (
          <>
            <SettingsSection
              title="Kitchen preferences"
              description="Personalize recipe suggestions and display settings"
              icon={<Leaf size={20} />}
            >
              <div className="settings-fields">
                <Field label="Diet">
                  <select name="diet" defaultValue={preferences.diet ?? 'all'}>
                    <option value="all">Any diet</option>
                    <option value="vegetarian">Vegetarian</option>
                    <option value="vegan">Vegan</option>
                    <option value="gluten-free">Gluten-free</option>
                  </select>
                </Field>
                <Field label="Measurement units" hint="Changes displayed quantities in My Fridge.">
                  <select name="units" defaultValue={preferences.units ?? 'metric'}>
                    <option value="metric">Metric</option>
                    <option value="imperial">Imperial</option>
                  </select>
                </Field>
                <Field
                  label="Currency"
                  hint="Saves your preferred currency. Marketplace prices and order totals are recorded in INR."
                >
                  <select name="currency" defaultValue={preferences.currency ?? 'INR'}>
                    <option value="INR">INR · Indian rupee</option>
                    <option value="USD">USD · US dollar</option>
                    <option value="EUR">EUR · Euro</option>
                    <option value="GBP">GBP · British pound</option>
                  </select>
                </Field>
                <Field label="Time zone" hint="Changes the date displayed in Overview.">
                  <input
                    name="timezone"
                    defaultValue={
                      preferences.timezone ?? Intl.DateTimeFormat().resolvedOptions().timeZone
                    }
                    placeholder="Asia/Kolkata"
                    required
                  />
                </Field>
              </div>
            </SettingsSection>
            <SettingsSection
              title="Notifications and privacy"
              description="Control alerts and image sharing preferences"
              icon={<ShieldCheck size={20} />}
            >
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  name="expiry_notifications"
                  defaultChecked={preferences.expiry_notifications !== false}
                />
                <span>
                  <strong>Freshness alerts</strong>
                  <small>See reminders for ingredients approaching their recorded date.</small>
                </span>
              </label>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  name="restock_notifications"
                  defaultChecked={preferences.restock_notifications !== false}
                />
                <span>
                  <strong>Low-stock alerts</strong>
                  <small>See a reminder when recorded stock falls below the threshold.</small>
                </span>
              </label>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  name="private_scans"
                  defaultChecked={preferences.private_scans !== false}
                />
                <span>
                  <strong>Keep scan-linked concepts local</strong>
                  <small>When enabled, scan-linked prompts stay on the FridgeMind server.</small>
                </span>
              </label>
            </SettingsSection>
          </>
        )}
        <div className="settings-submit">
          <Button type="submit" disabled={saving} icon={<Settings2 size={17} />}>
            {saving ? 'Saving…' : 'Save preferences'}
          </Button>
        </div>
      </form>
      {user.role === 'customer' && (
        <div className="settings-grid settings-extra">
          <SettingsSection
            title="Model availability"
            description="Services configured for this FridgeMind instance"
            icon={<BrainCircuit size={20} />}
          >
            {status.isPending ? (
              <Loading />
            ) : status.isError ? (
              <ErrorBox error={status.error} />
            ) : models ? (
              <div className="model-list">
                {Object.entries(models)
                  .filter(([key]) => !['food_classes', 'supported_classes'].includes(key))
                  .map(([key, value]) => (
                    <div key={key}>
                      <strong>
                        {key.replaceAll('_', ' ').replace(/^./, (char) => char.toUpperCase())}
                      </strong>
                      <span>{modelLabel(value)}</span>
                    </div>
                  ))}
              </div>
            ) : (
              <Empty title="Model status is unavailable" />
            )}
            <Link className="section-link" to="/fridge">
              Open My Fridge
            </Link>
          </SettingsSection>
          {demo && (
            <SettingsSection
              title="Demo data"
              description="Restore sample kitchen and shopping records"
              icon={<CircleHelp size={20} />}
            >
              {confirmReset ? (
                <div className="stack">
                  <p>
                    Reset this demo household to its original sample data? Changes made in this household
                    will be removed.
                  </p>
                  <div className="toolbar">
                    <Button
                      variant="danger"
                      disabled={saving}
                      onClick={() =>
                        void update(async () => {
                          await api('/demo/reset', { method: 'POST' });
                          setConfirmReset(false);
                        }, 'Demo data was reset.')
                      }
                    >
                      Confirm demo reset
                    </Button>
                    <Button variant="secondary" onClick={() => setConfirmReset(false)}>
                      Cancel
                    </Button>
                  </div>
                </div>
              ) : (
                <Button
                  variant="secondary"
                  icon={<RefreshCw size={16} />}
                  onClick={() => setConfirmReset(true)}
                >
                  Reset demo data
                </Button>
              )}
            </SettingsSection>
          )}
        </div>
      )}
    </>
  );
}

export function SettingsPage() {
  const { user } = useAuth();
  return user ? <AccountSettings key={user.id} user={user} /> : <Loading />;
}
