import { Link } from 'react-router-dom';
import {
  Activity,
  CalendarDays,
  ChevronRight,
  CircleDollarSign,
  Clock3,
  Coffee,
  Leaf,
  Refrigerator,
  ScanLine,
  ShoppingBasket,
  Timer,
  Trash2,
  type LucideIcon,
} from 'lucide-react';
import { useData } from './lib/api';
import { useAuth } from './lib/auth';
import { Badge, Card, Empty, ErrorBox, Loading } from './components/ui';

type Recipe = {
  id: number;
  name?: string;
  title?: string;
  image?: string;
  image_url?: string;
  minutes?: number;
  cooking_time?: number;
  time_minutes?: number;
  match?: number;
  match_percent?: number;
  difficulty?: string;
  missing?: unknown[];
};
type Inventory = {
  id: number;
  name: string;
  quantity: number;
  unit: string;
  expiry_date?: string;
  freshness?: string;
};
type Restock = {
  id?: number;
  name?: string;
  product?: string;
  reason?: string;
  quantity?: number;
  current_quantity?: number;
  unit?: string;
};
type Scan = {
  id: number;
  created_at?: string;
  timestamp?: string;
  image_url?: string;
  original_url?: string;
  detection_count?: number;
  detections?: unknown[];
  source?: string;
  demo?: boolean;
};
type DashboardData = {
  metrics: Record<string, number>;
  recipes: Recipe[];
  inventory: Inventory[];
  restock: Restock[];
  activity: {
    id?: number;
    label?: string;
    name?: string;
    description?: string;
    title?: string;
    action?: string;
    created_at?: string;
    timestamp?: string;
    quantity?: number;
    unit?: string;
  }[];
  recent_scan: Scan | null;
};

export function money(value: number, currency = 'INR') {
  const supported = ['INR', 'USD', 'EUR', 'GBP'].includes(currency) ? currency : 'INR';
  return new Intl.NumberFormat(supported === 'INR' ? 'en-IN' : 'en', {
    style: 'currency',
    currency: supported,
    maximumFractionDigits: 0,
  }).format(value);
}
function dateLabel(value?: string) {
  if (!value) return '';
  const date = new Date(value);
  return Number.isNaN(date.valueOf())
    ? ''
    : new Intl.DateTimeFormat('en', { month: 'short', day: 'numeric', year: 'numeric' }).format(date);
}
function todayLabel(timeZone?: string) {
  const options: Intl.DateTimeFormatOptions = { weekday: 'long', month: 'long', day: 'numeric' };
  try {
    return new Intl.DateTimeFormat('en', { ...options, timeZone }).format(new Date());
  } catch {
    return new Intl.DateTimeFormat('en', options).format(new Date());
  }
}
function SectionHeading({
  title,
  description,
  to,
  label,
}: {
  title: string;
  description?: string;
  to: string;
  label: string;
}) {
  return (
    <div className="section-heading">
      <div>
        <h2>{title}</h2>
        {description && <p>{description}</p>}
      </div>
      <Link className="section-link" to={to}>
        {label}
        <ChevronRight size={15} />
      </Link>
    </div>
  );
}
const stat = (
  icon: LucideIcon,
  title: string,
  to: string,
  color: string,
  value: string | number,
  detail: string,
) => ({ icon, title, to, color, value, detail });

export function Dashboard() {
  const { user } = useAuth();
  const query = useData<DashboardData>('/dashboard');
  if (query.isPending) return <Loading label="Opening your kitchen overview…" />;
  if (query.isError) return <ErrorBox error={query.error} />;
  const data = query.data;
  const first = user?.name.split(/\s+/)[0] ?? 'there';
  const currency = 'INR';
  const {
    products = 0,
    expiring = 0,
    low_stock = 0,
    spending = 0,
    savings = 0,
    waste = 0,
  } = data.metrics;
  const suggestions = data.recipes.slice(0, 3);
  const currentDate = todayLabel(user?.preferences.timezone);
  const stats = [
    stat(Refrigerator, 'Tracked products', '/fridge', 'green', products, 'In your inventory'),
    stat(Timer, 'Expiring soon', '/freshness', 'orange', expiring, 'Check what to use first'),
    stat(ShoppingBasket, 'Low stock', '/restock', 'sand', low_stock, 'On your restock radar'),
    stat(
      CircleDollarSign,
      'Grocery spending',
      '/insights',
      'green',
      money(spending, currency),
      `${money(savings, currency)} in estimated savings`,
    ),
  ];
  const scan = data.recent_scan;
  const photo = scan?.original_url ?? scan?.image_url;
  return (
    <div className="dashboard">
      <header className="dashboard-greeting">
        <div>
          <h1>Welcome back, {first}.</h1>
          <p>Here’s what’s happening in your kitchen.</p>
        </div>
        <div className="dashboard-date">
          <CalendarDays size={17} />
          {currentDate}
        </div>
      </header>
      <section className="dashboard-hero" aria-labelledby="hero-title">
        <div className="hero-copy">
          <div className="hero-kicker">
            <Leaf size={15} /> SMARTER KITCHEN
          </div>
          <h2 id="hero-title">
            Your kitchen. Your rhythm.
            <br />
            Smarter choices.
          </h2>
          <p>Scan your fridge to refresh your inventory and see what’s ready to use.</p>
          <Link to="/fridge?scan=1" className="button hero-button">
            <ScanLine size={18} /> Scan my fridge
          </Link>
        </div>
      </section>
      <div className="dashboard-stats">
        {stats.map(({ title, icon: Icon, value, to, color, detail }) => (
          <Link className="dashboard-stat" key={title} to={to}>
            <div className="stat-row">
              <span className={`stat-icon stat-${color}`}>
                <Icon size={20} />
              </span>
              <ChevronRight size={17} className="stat-chevron" />
            </div>
            <div className="stat-content">
              <span>{title}</span>
              <strong>{value}</strong>
              <small>{detail}</small>
            </div>
          </Link>
        ))}
      </div>
      <div className="dashboard-section-grid">
        <section className="panel dash-panel">
          <SectionHeading
            title="Recent fridge scan"
            description="Your latest refrigerator snapshot"
            to="/history"
            label="Scan history"
          />
          {scan ? (
            <Link className="scan-tile" to={`/history?scan=${scan.id}`}>
              {photo ? (
                <img src={photo} alt="Latest refrigerator scan" />
              ) : (
                <div className="scan-image-empty">
                  <Refrigerator size={40} />
                </div>
              )}
              <div className="scan-gradient">
                <div>
                  <strong>
                    {scan.demo || scan.source === 'demo' ? 'Demo fridge scan' : 'Latest fridge scan'}
                  </strong>
                  <span>
                    <Clock3 size={13} /> {dateLabel(scan.created_at ?? scan.timestamp)}
                  </span>
                </div>
                <Badge>{scan.detection_count ?? scan.detections?.length ?? 0} observations</Badge>
              </div>
            </Link>
          ) : (
            <Empty
              title="Start your fridge memory"
              description="Your first photograph will appear here after a scan."
              icon={<ScanLine size={26} />}
              action={
                <Link className="button button-secondary button-sm" to="/fridge?scan=1">
                  Add a scan
                </Link>
              }
            />
          )}
        </section>
        <section className="panel dash-panel">
          <SectionHeading
            title="Recommended recipes"
            description="Ideas using what you already have"
            to="/recipes"
            label="View recipes"
          />
          {suggestions.length ? (
            <div className="dashboard-recipes">
              {suggestions.map((recipe) => (
                <Link className="mini-recipe" key={recipe.id} to={`/recipes?recipe=${recipe.id}`}>
                  <div className="mini-recipe-photo">
                    {recipe.image_url || recipe.image ? (
                      <img src={recipe.image_url ?? recipe.image} alt="" />
                    ) : (
                      <Coffee size={22} />
                    )}
                  </div>
                  <div>
                    <strong>{recipe.title ?? recipe.name}</strong>
                    <small>
                      <Clock3 size={13} />{' '}
                      {recipe.minutes ?? recipe.time_minutes ?? recipe.cooking_time ?? '—'} min
                      {recipe.difficulty && <> · {recipe.difficulty}</>}
                    </small>
                  </div>
                  {typeof (recipe.match_percent ?? recipe.match) === 'number' ? (
                    <Badge tone="success">
                      {Math.round(recipe.match_percent ?? recipe.match ?? 0)}% match
                    </Badge>
                  ) : (
                    <ChevronRight size={17} />
                  )}
                </Link>
              ))}
            </div>
          ) : (
            <Empty
              title="See what you can cook"
              description="Add a few ingredients to get a recommendation."
              icon={<Coffee size={24} />}
            />
          )}
        </section>
      </div>
      <div className="dashboard-lower">
        <section className="panel dash-panel">
          <SectionHeading title="Restock recommendations" to="/restock" label="Restock list" />
          {data.restock.length ? (
            <div className="dash-list">
              {data.restock.slice(0, 4).map((item, i) => (
                <Link to="/restock" key={item.id ?? i}>
                  <span className="stat-icon stat-sand">
                    <ShoppingBasket size={16} />
                  </span>
                  <div>
                    <strong>{item.name ?? item.product}</strong>
                    <small>{item.reason}</small>
                  </div>
                  <ChevronRight size={16} />
                </Link>
              ))}
            </div>
          ) : (
            <Empty
              title="No items to restock"
              description="Your inventory has no current restock recommendations."
            />
          )}
        </section>
        <section className="panel dash-panel">
          <SectionHeading title="Recent activity" to="/insights" label="View insights" />
          {data.activity.length ? (
            <div className="dash-list">
              {data.activity.slice(0, 4).map((item, i) => (
                <Link to="/insights" key={item.id ?? i}>
                  <span className="stat-icon stat-green">
                    <Activity size={16} />
                  </span>
                  <div>
                    <strong>
                      {item.label ??
                        item.title ??
                        item.description ??
                        [item.action, item.name].filter(Boolean).join(' ')}
                    </strong>
                    <small>{dateLabel(item.created_at ?? item.timestamp)}</small>
                  </div>
                  <ChevronRight size={16} />
                </Link>
              ))}
            </div>
          ) : (
            <Empty title="Your kitchen activity starts here" />
          )}
        </section>
        <section className="panel dash-panel waste-panel">
          <SectionHeading title="Food waste" to="/insights" label="Waste insights" />
          <div className="waste-summary">
            <span className="stat-icon stat-orange">
              <Trash2 size={20} />
            </span>
            <div>
              <strong>{waste}</strong>
              <span>{waste === 1 ? 'recorded waste event' : 'recorded waste events'}</span>
            </div>
          </div>
          <Link to="/recipes?rescue=1" className="section-link waste-link">
            <Leaf size={16} /> Find recipes that use food expiring soon
          </Link>
        </section>
      </div>
    </div>
  );
}
