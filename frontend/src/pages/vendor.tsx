import { useState, type FormEvent } from 'react';
import {
  Banknote,
  ChartNoAxesColumn,
  ClipboardList,
  Edit3,
  MessageSquare,
  Package,
  Plus,
  Save,
  Star,
  Store,
  Trash2,
} from 'lucide-react';
import { api, useData } from '../lib/api';
import type { Listing, Order } from './commerce-data';
import { vendorStatuses } from './commerce-data';
import { categories } from './data';
import {
  Action,
  ActionFeedback,
  Blank,
  FeatureHeader,
  Feedback,
  Field,
  Modal,
  Panel,
  PanelHeading,
  QueryState,
  Select,
  Tag,
  calendarDate,
  currency,
  quantity,
  titleCase,
  useAction,
} from './feature-kit';
import { ProductPhoto } from './market';

type Profile = {
  id: number;
  name: string;
  description: string;
  delivery_fee: number;
  eta_min: number;
  eta_max: number;
  demo: boolean;
  rating: number;
  review_count: number;
  distance_km?: number | null;
};
type ShopListing = Listing & { description?: string; enabled?: boolean; offer_price?: number | null };
type Review = { id: number; rating: number; body: string; reviewer_name: string; created_at: string };
type Analytics = {
  orders: number;
  revenue: number;
  units_sold: number;
  series: { name: string; value: number }[];
};
type Vendor = {
  profile: Profile | null;
  listings: ShopListing[];
  orders: Order[];
  reviews: Review[];
  analytics: Analytics;
};

const modes = [
  { id: 'listings', label: 'Catalog', icon: Package },
  { id: 'orders', label: 'Orders', icon: ClipboardList },
  { id: 'reviews', label: 'Feedback', icon: MessageSquare },
  { id: 'analytics', label: 'Sales', icon: ChartNoAxesColumn },
  { id: 'profile', label: 'Profile', icon: Store },
] as const;

function VendorProfile({ profile }: { profile?: Profile | null }) {
  const action = useAction();
  const [name, setName] = useState(profile?.name ?? '');
  const [description, setDescription] = useState(profile?.description ?? '');
  const [fee, setFee] = useState(profile?.delivery_fee ?? 0);
  const [minimum, setMinimum] = useState(profile?.eta_min ?? 25);
  const [maximum, setMaximum] = useState(profile?.eta_max ?? 50);

  async function save(event: FormEvent) {
    event.preventDefault();
    await action.run(
      () =>
        api('/vendors/me', {
          method: 'PATCH',
          body: { name, description, delivery_fee: fee, eta_min: minimum, eta_max: maximum },
        }),
      'Store profile saved.',
    );
  }

  return (
    <Panel>
      <PanelHeading
        title={profile ? 'Store profile' : 'Create your store profile'}
        description="Set the store name and delivery options customers will see."
      />
      <form className="feature-form vendor-profile-form" onSubmit={save}>
        <Field label="Store name">
          <input
            required
            minLength={2}
            maxLength={120}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </Field>
        <Field label="Description">
          <textarea
            rows={3}
            maxLength={3000}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </Field>
        <div className="feature-form-grid">
          <Field label="Delivery fee (₹)">
            <input
              required
              type="number"
              min="0"
              max="10000"
              step="0.01"
              value={fee}
              onChange={(event) => setFee(Number(event.target.value))}
            />
          </Field>
          <Field label="Earliest delivery (min)">
            <input
              required
              type="number"
              min="5"
              max="240"
              step="1"
              value={minimum}
              onChange={(event) => setMinimum(Number(event.target.value))}
            />
          </Field>
          <Field label="Latest delivery (min)">
            <input
              required
              type="number"
              min={minimum}
              max="240"
              step="1"
              value={maximum}
              onChange={(event) => setMaximum(Number(event.target.value))}
            />
          </Field>
        </div>
        <ActionFeedback action={action} />
        <div>
          <Action type="submit" disabled={action.pending}>
            <Save size={17} /> Save profile
          </Action>
        </div>
      </form>
    </Panel>
  );
}

function ListingEditor({ item, onClose }: { item?: ShopListing; onClose: () => void }) {
  const [name, setName] = useState(item?.product_name ?? '');
  const [category, setCategory] = useState(item?.category ?? categories[0]);
  const [unit, setUnit] = useState(item?.unit ?? '');
  const [description, setDescription] = useState(item?.description ?? '');
  const [image, setImage] = useState(item?.image_url ?? '');
  const [price, setPrice] = useState(item?.list_price ?? 0);
  const [stock, setStock] = useState(item?.stock ?? 0);
  const [available, setAvailable] = useState(item?.enabled ?? item?.available ?? true);
  const [offer, setOffer] = useState(item?.offer ?? '');
  const [offerPrice, setOfferPrice] = useState(item?.offer_price?.toString() ?? '');
  const action = useAction();

  async function submit(event: FormEvent) {
    event.preventDefault();
    const body = {
      name,
      category,
      unit,
      description,
      image_url: image,
      price,
      stock,
      available,
      offer,
      offer_price: offerPrice ? Number(offerPrice) : null,
    };
    const response = await action.run(() =>
      api(item ? `/vendors/me/listings/${item.id}` : '/vendors/me/listings', {
        method: item ? 'PATCH' : 'POST',
        body,
      }),
    );
    if (response) onClose();
  }

  return (
    <Modal
      title={item ? `Edit listing for ${item.product_name}` : 'Create a product listing'}
      description="Manage your product details, price, stock, and offer."
      onClose={onClose}
    >
      <form className="feature-form" onSubmit={submit}>
        <div className="feature-form-grid">
          <Field label="Product name">
            <input
              required
              minLength={2}
              maxLength={120}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>
          <Select
            label="Category"
            value={category}
            options={categories.slice(0, 8).map((value) => ({ value, label: value }))}
            onChange={setCategory}
          />
          <Field label="Pack unit">
            <input
              required
              maxLength={55}
              value={unit}
              onChange={(event) => setUnit(event.target.value)}
              placeholder="500 g, 1 L, 6 pcs"
            />
          </Field>
          <Field label="Regular price (₹)">
            <input
              required
              type="number"
              min="0.01"
              max="100000"
              step="0.01"
              value={price}
              onChange={(event) => setPrice(Number(event.target.value))}
            />
          </Field>
          <Field label="Packs in stock">
            <input
              required
              type="number"
              min="0"
              max="100000"
              step="1"
              value={stock}
              onChange={(event) => setStock(Number(event.target.value))}
            />
          </Field>
          <Field label="Offer price (₹)">
            <input
              type="number"
              min="0.01"
              max={price || undefined}
              step="0.01"
              value={offerPrice}
              onChange={(event) => setOfferPrice(event.target.value)}
            />
          </Field>
          <Field label="Offer title">
            <input maxLength={120} value={offer} onChange={(event) => setOffer(event.target.value)} />
          </Field>
          <Field label="Product photo URL">
            <input
              maxLength={500}
              value={image}
              onChange={(event) => setImage(event.target.value)}
              placeholder="https://…"
            />
          </Field>
        </div>
        <Field label="Product description">
          <textarea
            rows={3}
            maxLength={3000}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </Field>
        <label className="feature-checkbox">
          <input
            type="checkbox"
            checked={available}
            onChange={(event) => setAvailable(event.target.checked)}
          />{' '}
          Listing is active
        </label>
        <ActionFeedback action={action} />
        <div className="feature-modal-actions">
          <Action secondary onClick={onClose}>
            Cancel
          </Action>
          <Action type="submit" disabled={action.pending}>
            <Save size={17} /> Save listing
          </Action>
        </div>
      </form>
    </Modal>
  );
}

function RemoveListing({ item, onClose }: { item: ShopListing; onClose: () => void }) {
  const action = useAction();
  async function remove() {
    const result = await action.run(() =>
      api(`/vendors/me/listings/${item.id}`, { method: 'DELETE' }).then(() => true),
    );
    if (result) onClose();
  }
  return (
    <Modal
      title="Remove product listing"
      description={`Remove your listing for ${item.product_name}?`}
      onClose={onClose}
    >
      <ActionFeedback action={action} />
      <div className="feature-modal-actions">
        <Action secondary onClick={onClose}>
          Cancel
        </Action>
        <Action danger onClick={remove} disabled={action.pending}>
          <Trash2 size={17} /> Remove listing
        </Action>
      </div>
    </Modal>
  );
}

function VendorOrder({ order }: { order: Order }) {
  const [status, setStatus] = useState(order.status);
  const action = useAction();
  const options = vendorStatuses.filter(
    (value, index) => index >= vendorStatuses.indexOf(order.status) || value === 'cancelled',
  );
  return (
    <details className="feature-details feature-order">
      <summary>
        <span>
          <strong>Order #{order.id}</strong>
          <small>{calendarDate(order.created_at)}</small>
        </span>
        <Tag tone={order.status === 'delivered' ? 'success' : 'neutral'}>{titleCase(order.status)}</Tag>
        <strong>{currency(order.total)}</strong>
      </summary>
      <div className="feature-form">
        {order.items.map((item, index) => (
          <div className="feature-item-row" key={item.id ?? index}>
            <div>
              <strong>{item.product_name}</strong>
              <small>
                {item.quantity} × {item.unit}
              </small>
            </div>
            <strong>{currency(item.quantity * item.price)}</strong>
          </div>
        ))}
        <p className="feature-secondary-text">
          {titleCase(order.delivery_option)} delivery · {order.address}
        </p>
        {!['delivered', 'cancelled'].includes(order.status) && (
          <div className="feature-filter-row feature-align-end">
            <Select
              label="Order status"
              value={status}
              onChange={setStatus}
              options={options.map((value) => ({ value, label: titleCase(value) }))}
            />
            <Action
              onClick={() =>
                void action.run(
                  () => api(`/vendors/me/orders/${order.id}`, { method: 'PATCH', body: { status } }),
                  'Order status updated.',
                )
              }
              disabled={status === order.status || action.pending}
            >
              Update status
            </Action>
          </div>
        )}
        <ActionFeedback action={action} />
      </div>
    </details>
  );
}

function VendorAnalytics({ analytics }: { analytics: Analytics }) {
  const max = Math.max(0, ...analytics.series.map((entry) => entry.value));
  return (
    <>
      <div className="feature-metrics three">
        <div className="feature-stat">
          <Tag tone="success">
            <Banknote size={15} /> Product revenue
          </Tag>
          <strong>{currency(analytics.revenue)}</strong>
        </div>
        <div className="feature-stat">
          <Tag tone="info">
            <ClipboardList size={15} /> Orders
          </Tag>
          <strong>{analytics.orders}</strong>
        </div>
        <div className="feature-stat">
          <Tag>
            <Package size={15} /> Units sold
          </Tag>
          <strong>{analytics.units_sold}</strong>
        </div>
      </div>
      <Panel>
        <PanelHeading
          title="Monthly product revenue"
          description="Revenue from recorded orders, excluding canceled orders."
        />
        {!analytics.series.length ? (
          <Blank
            title="No sales history yet"
            description="Revenue will appear when your store receives orders."
            icon={<ChartNoAxesColumn size={24} />}
          />
        ) : (
          <div className="feature-form">
            {analytics.series.map((entry) => (
              <div className="feature-meter" key={entry.name}>
                <div>
                  <strong>{entry.name}</strong>
                  <span>{currency(entry.value)}</span>
                </div>
                <meter aria-label={`${entry.name} revenue`} min={0} max={max || 1} value={entry.value} />
              </div>
            ))}
          </div>
        )}
      </Panel>
    </>
  );
}

export function VendorPage() {
  const [mode, setMode] = useState<(typeof modes)[number]['id']>('listings');
  const [editor, setEditor] = useState<ShopListing | 'new' | null>(null);
  const [remove, setRemove] = useState<ShopListing>();
  const state = useData<Vendor>('/vendors/me');
  const vendor = state.data;

  return (
    <div className="feature-page">
      <FeatureHeader
        title="Vendor Dashboard"
        description="Manage your catalog, orders, customer feedback, and sales."
        kicker={vendor?.profile?.name}
        actions={
          vendor?.profile && (
            <Action onClick={() => setEditor('new')}>
              <Plus size={17} /> Add listing
            </Action>
          )
        }
      />
      <Feedback tone="info">
        Orders and checkout are simulated on the demonstration marketplace.
      </Feedback>
      <QueryState loading={state.isLoading} error={state.error}>
        {vendor &&
          (!vendor.profile ? (
            <VendorProfile />
          ) : (
            <>
              <nav className="feature-vendor-nav" aria-label="Vendor tools">
                {modes.map((entry) => (
                  <Action secondary={mode !== entry.id} key={entry.id} onClick={() => setMode(entry.id)}>
                    <entry.icon size={17} /> {entry.label}
                  </Action>
                ))}
              </nav>
              {mode === 'profile' && <VendorProfile key={vendor.profile.id} profile={vendor.profile} />}
              {mode === 'analytics' && <VendorAnalytics analytics={vendor.analytics} />}
              {mode === 'orders' && (
                <Panel>
                  <PanelHeading
                    title="Store orders"
                    description="Review and update the orders assigned to your store."
                  />
                  {!vendor.orders.length ? (
                    <Blank
                      title="No orders assigned"
                      description="Orders appear when households check out with one of your listings."
                      icon={<ClipboardList size={24} />}
                    />
                  ) : (
                    <div className="feature-form">
                      {vendor.orders.map((order) => (
                        <VendorOrder key={order.id} order={order} />
                      ))}
                    </div>
                  )}
                </Panel>
              )}
              {mode === 'reviews' && (
                <Panel>
                  <PanelHeading
                    title="Customer feedback"
                    description={`${quantity(vendor.profile.rating)} average rating across ${vendor.profile.review_count} reviews`}
                    action={<Star size={21} />}
                  />
                  {!vendor.reviews.length ? (
                    <Blank
                      title="No feedback yet"
                      description="Customer reviews will appear here after delivery."
                      icon={<MessageSquare size={24} />}
                    />
                  ) : (
                    vendor.reviews.map((review) => (
                      <div className="feature-item-row" key={review.id}>
                        <div className="feature-row-icon">
                          <Star size={18} />
                        </div>
                        <div>
                          <strong>{review.reviewer_name}</strong>
                          <small>{review.body}</small>
                          <small>{calendarDate(review.created_at)}</small>
                        </div>
                        <Tag tone="success">{review.rating}/5</Tag>
                      </div>
                    ))
                  )}
                </Panel>
              )}
              {mode === 'listings' && (
                <Panel>
                  <PanelHeading
                    title="Product catalog"
                    description={`${vendor.listings.length} active and inactive listings`}
                  />
                  {!vendor.listings.length ? (
                    <Blank
                      title="Your catalog is empty"
                      description="Add a grocery product to create your first listing."
                      icon={<Package size={24} />}
                      action={
                        <Action onClick={() => setEditor('new')}>
                          <Plus size={16} /> Add listing
                        </Action>
                      }
                    />
                  ) : (
                    <div className="feature-table-scroll">
                      <table className="feature-table">
                        <thead>
                          <tr>
                            <th>Product</th>
                            <th>Price</th>
                            <th>Stock</th>
                            <th>Availability</th>
                            <th>Offer</th>
                            <th>Actions</th>
                          </tr>
                        </thead>
                        <tbody>
                          {vendor.listings.map((item) => (
                            <tr key={item.id}>
                              <td>
                                <div className="feature-cart-product">
                                  <div className="feature-cart-thumb">
                                    <ProductPhoto src={item.image_url} category={item.category} />
                                  </div>
                                  <div>
                                    <strong>{item.product_name}</strong>
                                    <small>
                                      {item.category} · {item.unit}
                                    </small>
                                  </div>
                                </div>
                              </td>
                              <td>
                                {currency(item.price)}
                                {item.list_price > item.price && (
                                  <small>Regular {currency(item.list_price)}</small>
                                )}
                              </td>
                              <td>{item.stock} packs</td>
                              <td>
                                <Tag tone={item.available ? 'success' : 'warning'}>
                                  {item.available
                                    ? 'Available'
                                    : item.enabled
                                      ? 'Out of stock'
                                      : 'Inactive'}
                                </Tag>
                              </td>
                              <td>{item.offer || '—'}</td>
                              <td>
                                <div className="feature-inline compact">
                                  <Action
                                    secondary
                                    iconOnly
                                    label={`Edit ${item.product_name}`}
                                    onClick={() => setEditor(item)}
                                  >
                                    <Edit3 size={15} />
                                  </Action>
                                  <Action
                                    secondary
                                    iconOnly
                                    label={`Remove ${item.product_name}`}
                                    onClick={() => setRemove(item)}
                                  >
                                    <Trash2 size={15} />
                                  </Action>
                                </div>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </Panel>
              )}
            </>
          ))}
      </QueryState>
      {editor && (
        <ListingEditor item={editor === 'new' ? undefined : editor} onClose={() => setEditor(null)} />
      )}
      {remove && <RemoveListing item={remove} onClose={() => setRemove(undefined)} />}
    </div>
  );
}
