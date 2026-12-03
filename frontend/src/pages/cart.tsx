import { useState, type FormEvent } from 'react';
import {
  ArrowLeft,
  Check,
  CheckCircle2,
  CreditCard,
  History,
  MapPin,
  Minus,
  Package,
  Plus,
  ShoppingBasket,
  ShoppingCart,
  Star,
  Store,
  Trash2,
  Truck,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { api, useData } from '../lib/api';
import type { Cart, CartItem, Order, OrderVendor } from './commerce-data';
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

function CartLine({ item }: { item: CartItem }) {
  const [selected, setSelected] = useState('');
  const action = useAction();
  function change(nextQuantity: number) {
    void action.run(() =>
      api(`/cart/items/${item.cart_item_id}`, {
        method: nextQuantity ? 'PATCH' : 'DELETE',
        ...(nextQuantity ? { body: { quantity: nextQuantity } } : {}),
      }),
    );
  }

  function switchVendor() {
    if (selected)
      void action.run(
        () =>
          api(`/cart/items/${item.cart_item_id}/switch`, {
            method: 'POST',
            body: { listing_id: Number(selected) },
          }),
        'Vendor changed.',
      );
  }

  const alternatives = (item.alternatives ?? []).filter(
    (alternative) => alternative.available && alternative.stock >= item.quantity,
  );
  return (
    <article className="feature-cart-line">
      <div className="feature-cart-product">
        <div className="feature-cart-thumb">
          <ProductPhoto src={item.image_url} category={item.category} />
        </div>
        <div>
          <strong>{item.product_name}</strong>
          <small>
            {currency(item.price)} per {item.unit}
          </small>
        </div>
      </div>
      <div className="feature-inline compact feature-cart-controls">
        <Action
          secondary
          iconOnly
          label={`Decrease ${item.product_name} quantity`}
          disabled={action.pending || item.quantity <= 1}
          onClick={() => change(item.quantity - 1)}
        >
          <Minus size={15} />
        </Action>
        <strong className="feature-cart-quantity">{item.quantity}</strong>
        <Action
          secondary
          iconOnly
          label={`Increase ${item.product_name} quantity`}
          disabled={action.pending || item.quantity >= item.stock}
          onClick={() => change(item.quantity + 1)}
        >
          <Plus size={15} />
        </Action>
        <Action
          secondary
          iconOnly
          label={`Remove ${item.product_name}`}
          disabled={action.pending}
          onClick={() => change(0)}
        >
          <Trash2 size={15} />
        </Action>
      </div>
      <strong className="feature-cart-price">{currency(item.line_total)}</strong>
      {alternatives.length > 0 && (
        <details className="feature-details feature-cart-alternatives">
          <summary>Compare alternative vendors</summary>
          <div className="feature-filter-row feature-align-end">
            <Select
              label="Alternative listing"
              value={selected}
              onChange={setSelected}
              options={[
                { value: '', label: 'Choose a vendor' },
                ...alternatives.map((alternative) => ({
                  value: String(alternative.id),
                  label: `${alternative.vendor_name} · ${currency(alternative.price)} + ${currency(alternative.delivery_fee)} delivery`,
                })),
              ]}
            />
            <Action secondary onClick={switchVendor} disabled={!selected || action.pending}>
              Switch vendor
            </Action>
          </div>
        </details>
      )}
      {(action.error || action.success) && (
        <div className="feature-cart-alternatives">
          <ActionFeedback action={action} />
        </div>
      )}
    </article>
  );
}

function MoneySummary({
  subtotal,
  delivery,
  total,
  savings,
  priorityFee,
}: {
  subtotal: number;
  delivery: number;
  total: number;
  savings: number;
  priorityFee: number;
}) {
  return (
    <dl className="feature-money">
      <div>
        <dt>Items subtotal</dt>
        <dd>{currency(subtotal)}</dd>
      </div>
      <div>
        <dt>Vendor delivery fees</dt>
        <dd>{currency(delivery)}</dd>
      </div>
      {priorityFee > 0 && (
        <div>
          <dt>Priority delivery</dt>
          <dd>{currency(priorityFee)}</dd>
        </div>
      )}
      {savings > 0 && (
        <div className="feature-savings">
          <dt>Estimated savings</dt>
          <dd>{currency(savings)}</dd>
        </div>
      )}
      <div className="feature-money-total">
        <dt>Order total</dt>
        <dd>{currency(total + priorityFee)}</dd>
      </div>
    </dl>
  );
}

function ReviewVendor({ vendor, onClose }: { vendor: OrderVendor; onClose: () => void }) {
  const [rating, setRating] = useState('5');
  const [body, setBody] = useState('');
  const action = useAction();
  async function submit(event: FormEvent) {
    event.preventDefault();
    const result = await action.run(() =>
      api('/vendors/reviews', {
        method: 'POST',
        body: { order_vendor_id: vendor.id, rating: Number(rating), body },
      }),
    );
    if (result) onClose();
  }
  return (
    <Modal
      title={`Review ${vendor.vendor_name}`}
      description="Leave feedback on this demonstration order."
      onClose={onClose}
    >
      <form className="feature-form" onSubmit={submit}>
        <Select
          label="Rating"
          value={rating}
          onChange={setRating}
          options={[5, 4, 3, 2, 1].map((value) => ({
            value: String(value),
            label: `${value} ${value === 1 ? 'star' : 'stars'}`,
          }))}
        />
        <Field label="Feedback">
          <textarea
            rows={3}
            required
            maxLength={1000}
            value={body}
            onChange={(event) => setBody(event.target.value)}
          />
        </Field>
        <ActionFeedback action={action} />
        <div className="feature-modal-actions">
          <Action secondary onClick={onClose}>
            Cancel
          </Action>
          <Action type="submit" disabled={action.pending}>
            <Star size={17} /> Submit review
          </Action>
        </div>
      </form>
    </Modal>
  );
}

function Orders() {
  const [review, setReview] = useState<OrderVendor>();
  const orders = useData<Order[]>('/orders');
  return (
    <Panel>
      <PanelHeading
        title="Order history"
        description="Orders placed through the simulated checkout."
        action={<History size={21} />}
      />
      <QueryState loading={orders.isLoading} error={orders.error}>
        {!orders.data?.length ? (
          <Blank
            title="No orders yet"
            description="Your demonstration orders will appear after checkout."
            icon={<Package size={24} />}
          />
        ) : (
          <div className="feature-form">
            {orders.data.map((order) => (
              <details className="feature-details feature-order" key={order.id}>
                <summary>
                  <span>
                    <strong>Order #{order.id}</strong>
                    <small>
                      {calendarDate(order.created_at)} ·{' '}
                      {quantity(order.items.reduce((total, item) => total + item.quantity, 0))} items
                    </small>
                  </span>
                  <Tag tone={order.status === 'delivered' ? 'success' : 'neutral'}>
                    {titleCase(order.status)}
                  </Tag>
                  <strong>{currency(order.total)}</strong>
                </summary>
                <div className="feature-form">
                  <div className="feature-order-items">
                    {order.items.map((item, index) => (
                      <div className="feature-item-row" key={item.id ?? index}>
                        <div>
                          <strong>{item.product_name}</strong>
                          <small>
                            {item.vendor_name} · {item.quantity} × {item.unit}
                          </small>
                        </div>
                        <strong>{currency(item.price * item.quantity)}</strong>
                      </div>
                    ))}
                  </div>
                  {order.address && (
                    <p className="feature-inline feature-secondary-text">
                      <MapPin size={17} /> {order.address}
                    </p>
                  )}
                  {!!order.vendors?.length && (
                    <div>
                      {order.vendors.map((vendor) => (
                        <div className="feature-item-row" key={vendor.id}>
                          <strong>{vendor.vendor_name}</strong>
                          <Tag>{titleCase(vendor.status)}</Tag>
                          {vendor.status === 'delivered' && !vendor.reviewed && (
                            <Action secondary onClick={() => setReview(vendor)}>
                              <Star size={15} /> Leave review
                            </Action>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                  <MoneySummary
                    subtotal={order.subtotal}
                    delivery={order.delivery}
                    total={order.total}
                    savings={order.savings}
                    priorityFee={0}
                  />
                </div>
              </details>
            ))}
          </div>
        )}
      </QueryState>
      {review && <ReviewVendor vendor={review} onClose={() => setReview(undefined)} />}
    </Panel>
  );
}

export function CartPage() {
  const [step, setStep] = useState<'cart' | 'delivery' | 'payment' | 'placed' | 'history'>('cart');
  const [delivery, setDelivery] = useState('standard');
  const [address, setAddress] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [order, setOrder] = useState<Order>();
  const data = useData<Cart>('/cart');
  const action = useAction();
  const cart = data.data;
  const deliveryOptions = cart?.delivery_options ?? [{ id: 'standard', fee: 0 }];
  const priorityFee =
    (deliveryOptions.find((option) => option.id === delivery)?.fee ?? 0) * (cart?.groups.length ?? 0);

  async function checkout(event: FormEvent) {
    event.preventDefault();
    if (!confirmed) return;
    const placed = await action.run(() =>
      api<Order>('/cart/checkout', {
        method: 'POST',
        body: { address, delivery_option: delivery, payment_method: 'simulated' },
      }),
    );
    if (placed) {
      setOrder(placed);
      setStep('placed');
      setConfirmed(false);
    }
  }

  return (
    <div className="feature-page">
      <FeatureHeader
        title="Shopping Cart"
        description="Review your groceries by vendor and place a simulated order."
        actions={
          <Action
            secondary
            onClick={() => setStep((current) => (current === 'history' ? 'cart' : 'history'))}
          >
            <History size={17} /> {step === 'history' ? 'Back to cart' : 'Order history'}
          </Action>
        }
      />
      {step === 'history' ? (
        <Orders />
      ) : step === 'placed' && order ? (
        <Panel>
          <Blank
            title={`Demo order #${order.id} placed`}
            description={`Your simulated order total is ${currency(order.total)}. No payment was collected.`}
            icon={<CheckCircle2 size={29} />}
            action={
              <div className="feature-inline">
                <Action onClick={() => setStep('history')}>
                  <History size={17} /> View order history
                </Action>
                <Link className="feature-button feature-secondary" to="/marketplace">
                  Continue shopping
                </Link>
              </div>
            }
          />
        </Panel>
      ) : (
        <QueryState loading={data.isLoading} error={data.error}>
          {!cart?.groups.length ? (
            <Panel>
              <Blank
                title="Your cart is empty"
                description="Find groceries and compare vendor listings in the marketplace."
                icon={<ShoppingCart size={25} />}
                action={
                  <Link className="feature-button" to="/marketplace">
                    <ShoppingBasket size={17} /> Browse groceries
                  </Link>
                }
              />
            </Panel>
          ) : (
            <>
              <nav className="feature-checkout-steps" aria-label="Checkout steps">
                {(
                  [
                    { key: 'cart', label: 'Cart review' },
                    { key: 'delivery', label: 'Delivery and address' },
                    { key: 'payment', label: 'Payment summary' },
                  ] as const
                ).map((entry, index) => (
                  <span
                    key={entry.key}
                    className={`feature-checkout-step ${step === entry.key ? 'active' : ''}`}
                    aria-current={step === entry.key ? 'step' : undefined}
                  >
                    <b>{index + 1}</b>
                    {entry.label}
                  </span>
                ))}
              </nav>
              <div className="feature-columns feature-cart-columns">
                {step === 'cart' ? (
                  <div className="feature-form">
                    {cart.groups.map((group) => (
                      <Panel key={group.vendor_id}>
                        <PanelHeading
                          title={group.vendor_name}
                          description={`Delivery ${currency(group.delivery_fee)} · Items ${currency(group.subtotal)}`}
                          action={<Store size={22} className="feature-terra" />}
                        />
                        {group.items.map((item) => (
                          <CartLine item={item} key={item.cart_item_id} />
                        ))}
                      </Panel>
                    ))}
                  </div>
                ) : step === 'delivery' ? (
                  <Panel>
                    <PanelHeading
                      title="Delivery and address"
                      description="Choose a delivery service for this demo order."
                      action={<Truck size={22} className="feature-terra" />}
                    />
                    <form
                      className="feature-form"
                      onSubmit={(event) => {
                        event.preventDefault();
                        if (address.trim().length >= 8) setStep('payment');
                      }}
                    >
                      <Select
                        label="Delivery option"
                        value={delivery}
                        onChange={setDelivery}
                        options={deliveryOptions.map((option) => ({
                          value: option.id,
                          label: `${titleCase(option.id)} · ${option.fee ? `+${currency(option.fee)} per vendor` : 'no additional fee'}`,
                        }))}
                      />
                      <Field label="Delivery address">
                        <textarea
                          rows={3}
                          minLength={8}
                          maxLength={500}
                          required
                          value={address}
                          onChange={(event) => setAddress(event.target.value)}
                          placeholder="House or apartment number, street, city, and postal code"
                        />
                      </Field>
                      <Feedback tone="info">
                        A sample address works for this demonstration. No groceries will be delivered.
                      </Feedback>
                      <div className="feature-modal-actions">
                        <Action secondary onClick={() => setStep('cart')}>
                          <ArrowLeft size={17} /> Back to cart
                        </Action>
                        <Action type="submit">Review payment</Action>
                      </div>
                    </form>
                  </Panel>
                ) : (
                  <Panel>
                    <PanelHeading
                      title="Payment summary"
                      description="Check your order and place it using demonstration payment."
                      action={<CreditCard size={22} className="feature-terra" />}
                    />
                    <form className="feature-form" onSubmit={checkout}>
                      <div className="feature-item-row">
                        <div className="feature-row-icon">
                          <MapPin size={19} />
                        </div>
                        <div>
                          <strong>Delivery address</strong>
                          <small>{address}</small>
                        </div>
                      </div>
                      <div className="feature-item-row">
                        <div className="feature-row-icon">
                          <Truck size={19} />
                        </div>
                        <div>
                          <strong>{titleCase(delivery)} delivery</strong>
                          <small>
                            {cart.groups.length} {cart.groups.length === 1 ? 'vendor' : 'vendors'}
                          </small>
                        </div>
                      </div>
                      <div className="feature-item-row">
                        <div className="feature-row-icon">
                          <CreditCard size={19} />
                        </div>
                        <div>
                          <strong>Simulated payment</strong>
                          <small>No card information is needed.</small>
                        </div>
                      </div>
                      <label className="feature-checkbox">
                        <input
                          required
                          checked={confirmed}
                          type="checkbox"
                          onChange={(event) => setConfirmed(event.target.checked)}
                        />{' '}
                        I’m ready to place this simulated order.
                      </label>
                      <ActionFeedback action={action} />
                      <div className="feature-modal-actions">
                        <Action secondary onClick={() => setStep('delivery')}>
                          <ArrowLeft size={17} /> Edit delivery
                        </Action>
                        <Action type="submit" disabled={!confirmed || action.pending}>
                          <Check size={17} /> {action.pending ? 'Placing order…' : 'Place demo order'}
                        </Action>
                      </div>
                    </form>
                  </Panel>
                )}
                <Panel className="feature-order-summary">
                  <PanelHeading
                    title="Order summary"
                    description={`${cart.item_count} ${cart.item_count === 1 ? 'item' : 'items'} · ${cart.groups.length} ${cart.groups.length === 1 ? 'vendor' : 'vendors'}`}
                  />
                  <MoneySummary
                    subtotal={cart.subtotal}
                    delivery={cart.delivery}
                    total={cart.total}
                    savings={cart.savings}
                    priorityFee={step === 'cart' ? 0 : priorityFee}
                  />
                  <Feedback tone="info">Demonstration prices and checkout.</Feedback>
                  {step === 'cart' && (
                    <Action onClick={() => setStep('delivery')}>
                      <Truck size={17} /> Continue to delivery
                    </Action>
                  )}
                </Panel>
              </div>
            </>
          )}
        </QueryState>
      )}
    </div>
  );
}
