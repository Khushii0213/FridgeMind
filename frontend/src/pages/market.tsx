import { useState, type FormEvent, type ReactNode } from 'react';
import {
  Apple,
  ArrowDownUp,
  ArrowLeft,
  ArrowRight,
  BadgePercent,
  Box,
  Carrot,
  Clock3,
  Coffee,
  Croissant,
  Droplets,
  Milk,
  PackageCheck,
  Search,
  ShoppingBasket,
  ShoppingCart,
  Star,
  Store,
  Truck,
  Wheat,
} from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, useData } from '../lib/api';
import type { Listing, Product } from './commerce-data';
import { categories } from './data';
import {
  Action,
  ActionFeedback,
  Blank,
  FeatureHeader,
  Feedback,
  Field,
  Panel,
  PanelHeading,
  QueryState,
  Select,
  Tag,
  currency,
  quantity,
  titleCase,
  useAction,
} from './feature-kit';

type MarketResponse = {
  items: Product[];
  categories: string[];
  total: number;
  page: number;
  page_size: number;
  demo: boolean;
};
type MarketDetail = Product & { listings: Listing[]; rank_explanation: string };

const categoryIcons: { [part: string]: ReactNode } = {
  fruit: <Apple size={18} />,
  vegetable: <Carrot size={18} />,
  dairy: <Milk size={18} />,
  bakery: <Croissant size={18} />,
  beverage: <Coffee size={18} />,
  grain: <Wheat size={18} />,
  packaged: <Box size={18} />,
  household: <Droplets size={18} />,
};

export function CategoryIcon({ category }: { category: string }) {
  return (
    Object.entries(categoryIcons).find(([key]) => category.toLowerCase().includes(key))?.[1] ?? (
      <ShoppingBasket size={18} />
    )
  );
}

export function ProductPhoto({
  src,
  category,
  alt = '',
}: {
  src?: string | null;
  category: string;
  alt?: string;
}) {
  const [failed, setFailed] = useState(false);
  return src && !failed ? (
    <img src={src} alt={alt} onError={() => setFailed(true)} loading="lazy" />
  ) : (
    <CategoryIcon category={category} />
  );
}

function MarketTile({ product, href }: { product: Product; href: string }) {
  return (
    <Panel className="feature-card-tile market-tile">
      <Link
        className="feature-food-photo market-photo"
        to={href}
        aria-label={`Compare vendors for ${product.name}`}
      >
        <ProductPhoto src={product.image_url} category={product.category} alt={product.name} />
        <span className="feature-photo-label">
          <Tag>{product.category}</Tag>
        </span>
      </Link>
      <div className="feature-tile-content">
        <h2>
          <Link to={href}>{product.name}</Link>
        </h2>
        <p className="feature-market-description">{product.description}</p>
        <p>
          {product.unit} · {product.listing_count} {product.listing_count === 1 ? 'vendor' : 'vendors'}
        </p>
        <div className="feature-tile-footer">
          <div>
            {typeof product.price === 'number' && product.price > 0 ? (
              <>
                <small>From</small>
                <strong className="feature-item-price">{currency(product.price)}</strong>
              </>
            ) : (
              <Tag tone="warning">Unavailable</Tag>
            )}
          </div>
          <Link className="feature-button feature-secondary" to={href}>
            Compare vendors
          </Link>
        </div>
      </div>
    </Panel>
  );
}

function VendorOffer({ listing }: { listing: Listing }) {
  const [amount, setAmount] = useState(1);
  const action = useAction();
  const isAvailable = listing.available && listing.stock > 0;
  function add(event: FormEvent) {
    event.preventDefault();
    void action.run(
      () => api('/cart/items', { method: 'POST', body: { listing_id: listing.id, quantity: amount } }),
      `Added ${quantity(amount)} to your cart.`,
    );
  }

  return (
    <div className="feature-vendor-offer">
      <div className="feature-vendor-tags">
        {listing.tags?.map((tag) => (
          <Tag
            key={tag}
            tone={tag.toLowerCase().replaceAll('_', ' ') === 'best value' ? 'success' : 'info'}
          >
            {titleCase(tag)}
          </Tag>
        ))}
      </div>
      <div className="feature-inline">
        <span className="feature-row-icon">
          <Store size={19} />
        </span>
        <div>
          <h3>{listing.vendor_name}</h3>
          <p className="feature-rating">
            <Star size={14} /> {Number(listing.rating).toFixed(1)} · {listing.review_count} reviews
          </p>
        </div>
      </div>
      <div className="feature-price-line">
        <strong>{currency(listing.price)}</strong>
        {listing.list_price > listing.price && <del>{currency(listing.list_price)}</del>}
        <span> / {listing.unit}</span>
      </div>
      {listing.offer && (
        <Tag tone="warning">
          <BadgePercent size={14} /> {listing.offer}
        </Tag>
      )}
      <dl className="feature-offer-stats">
        <div>
          <dt>
            <Truck size={16} /> Delivery
          </dt>
          <dd>{listing.delivery_fee ? currency(listing.delivery_fee) : 'Free'}</dd>
        </div>
        <div>
          <dt>
            <Clock3 size={16} /> Estimated time
          </dt>
          <dd>
            {listing.eta_min}–{listing.eta_max} min
          </dd>
        </div>
        {listing.distance_km != null && (
          <div>
            <dt>Distance</dt>
            <dd>{quantity(listing.distance_km)} km</dd>
          </div>
        )}
        <div>
          <dt>
            <PackageCheck size={16} /> Availability
          </dt>
          <dd>{isAvailable ? `${listing.stock} in stock` : 'Unavailable'}</dd>
        </div>
      </dl>
      <form className="feature-offer-add" onSubmit={add}>
        <Field label="Packs">
          <input
            type="number"
            min="1"
            max={listing.stock}
            step="1"
            value={amount}
            disabled={!isAvailable}
            onChange={(event) => setAmount(Number(event.target.value))}
          />
        </Field>
        <Action type="submit" disabled={!isAvailable || action.pending}>
          <ShoppingCart size={16} /> Add to cart
        </Action>
      </form>
      <ActionFeedback action={action} />
    </div>
  );
}

function ProductDetail({ id, back }: { id: string; back: () => void }) {
  const product = useData<MarketDetail>(`/marketplace/${id}`);
  return (
    <div className="feature-page">
      <div>
        <Action secondary onClick={back}>
          <ArrowLeft size={17} /> All groceries
        </Action>
      </div>
      <QueryState loading={product.isLoading} error={product.error}>
        {product.data && (
          <>
            <Panel className="feature-product-hero">
              <div className="feature-food-photo market-photo">
                <ProductPhoto
                  src={product.data.image_url}
                  category={product.data.category}
                  alt={product.data.name}
                />
              </div>
              <FeatureHeader
                title={product.data.name}
                description={product.data.description}
                kicker={product.data.category}
                actions={<Tag tone="warning">Demo listings</Tag>}
              />
            </Panel>
            <Panel>
              <PanelHeading
                title="Compare vendors"
                description="Prices, stock, and delivery estimates are simulated."
                action={<ArrowDownUp size={21} />}
              />
              {product.data.listings.length ? (
                <div className="feature-vendor-comparison">
                  {product.data.listings.map((listing) => (
                    <VendorOffer key={listing.id} listing={listing} />
                  ))}
                </div>
              ) : (
                <Blank
                  title="No listings available"
                  description="This grocery is currently out of the demonstration catalog."
                  icon={<Store size={24} />}
                />
              )}
              {product.data.rank_explanation && (
                <details className="feature-details feature-after-image">
                  <summary>How Best Value is calculated</summary>
                  <p>{product.data.rank_explanation}</p>
                </details>
              )}
            </Panel>
          </>
        )}
      </QueryState>
    </div>
  );
}

export function MarketPage() {
  const [params, setParams] = useSearchParams();
  const q = params.get('q') || '';
  const category = params.get('category') || '';
  const sort = params.get('sort') || 'featured';
  const productId = params.get('product');
  const inStock = params.get('available') === 'true';
  const minPrice = params.get('min') || '';
  const maxPrice = params.get('max') || '';
  const invalidRange = !!minPrice && !!maxPrice && Number(minPrice) > Number(maxPrice);
  const page = Math.max(1, Number(params.get('page')) || 1);
  const market = useData<MarketResponse>(
    !productId && !invalidRange
      ? `/marketplace?q=${encodeURIComponent(q)}&category=${encodeURIComponent(category)}&sort=${encodeURIComponent(sort)}&page=${page}&available_only=${inStock}${minPrice ? `&min_price=${encodeURIComponent(minPrice)}` : ''}${maxPrice ? `&max_price=${encodeURIComponent(maxPrice)}` : ''}`
      : null,
  );
  const cart = useData<{ item_count: number }>('/cart');
  const pages = Math.max(1, Math.ceil((market.data?.total ?? 0) / (market.data?.page_size ?? 12)));
  const options = [
    { value: '', label: 'All categories' },
    ...(market.data?.categories ?? categories.slice(0, 8)).map((value) => ({ value, label: value })),
  ];

  function change(key: string, value: string) {
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        if (value) next.set(key, value);
        else next.delete(key);
        if (key !== 'page' && key !== 'product') next.delete('page');
        return next;
      },
      { replace: key === 'q' },
    );
  }

  function productHref(id: number) {
    const next = new URLSearchParams(params);
    next.set('product', String(id));
    return `/marketplace?${next.toString()}`;
  }

  if (productId) return <ProductDetail id={productId} back={() => change('product', '')} />;
  return (
    <div className="feature-page">
      <FeatureHeader
        title="Grocery Marketplace"
        description="Find the groceries you need and compare neighborhood vendors."
        actions={
          <Link className="feature-button" to="/cart">
            <ShoppingCart size={17} /> View cart
            {cart.data?.item_count ? ` (${cart.data.item_count})` : ''}
          </Link>
        }
      />
      <div className="feature-market-banner">
        <div className="feature-recipe-banner-icon">
          <ShoppingBasket size={27} />
        </div>
        <div>
          <h2>Shop your way</h2>
          <p>Compare prices and delivery from one place.</p>
        </div>
        <Tag tone="warning">Demonstration marketplace</Tag>
      </div>
      <Panel className="feature-filter-panel">
        <div className="feature-market-categories" aria-label="Grocery categories">
          {options.map((option) => (
            <button
              type="button"
              className={`feature-category ${category === option.value ? 'active' : ''}`}
              key={option.value}
              onClick={() => change('category', option.value)}
            >
              <CategoryIcon category={option.value} />
              <span>{option.label}</span>
            </button>
          ))}
        </div>
        <div className="feature-filter-row feature-market-filters">
          <Field label="Search groceries">
            <span className="feature-search">
              <Search size={17} />
              <input
                type="search"
                maxLength={100}
                placeholder="Search fruit, milk, bread, and more"
                value={q}
                onChange={(event) => change('q', event.target.value)}
              />
            </span>
          </Field>
          <Select
            label="Sort by"
            value={sort}
            onChange={(value) => change('sort', value)}
            options={[
              { value: 'featured', label: 'Recommended' },
              { value: 'price_asc', label: 'Price, low to high' },
              { value: 'price_desc', label: 'Price, high to low' },
              { value: 'name', label: 'Name, A to Z' },
            ]}
          />
          <Field label="Min price (₹)">
            <input
              type="number"
              min="0"
              step="0.01"
              value={minPrice}
              onChange={(event) => change('min', event.target.value)}
            />
          </Field>
          <Field label="Max price (₹)">
            <input
              type="number"
              min="0"
              step="0.01"
              value={maxPrice}
              onChange={(event) => change('max', event.target.value)}
            />
          </Field>
          <label className="feature-checkbox">
            <input
              type="checkbox"
              checked={inStock}
              onChange={(event) => change('available', event.target.checked ? 'true' : '')}
            />{' '}
            In stock only
          </label>
        </div>
      </Panel>
      <Feedback tone="info">
        All listings, prices, stock, ratings, and delivery estimates are demonstration data.
      </Feedback>
      {invalidRange ? (
        <Feedback>The maximum price must be at least the minimum price.</Feedback>
      ) : (
        <QueryState loading={market.isLoading} error={market.error}>
          {!market.data?.items.length ? (
            <Panel>
              <Blank
                title="No matching groceries"
                description="Try a different search, category, or availability filter."
                icon={<ShoppingBasket size={24} />}
              />
            </Panel>
          ) : (
            <>
              <div className="feature-results-line">
                <strong>
                  {market.data.total} {market.data.total === 1 ? 'product' : 'products'}
                </strong>
                <span>
                  Page {page} of {pages}
                </span>
              </div>
              <div className="feature-tile-grid market-grid">
                {market.data.items.map((product) => (
                  <MarketTile product={product} key={product.id} href={productHref(product.id)} />
                ))}
              </div>
              {pages > 1 && (
                <div className="feature-inline feature-pagination">
                  <Action
                    secondary
                    onClick={() => change('page', String(page - 1))}
                    disabled={page <= 1}
                  >
                    <ArrowLeft size={17} /> Previous
                  </Action>
                  <Action
                    secondary
                    onClick={() => change('page', String(page + 1))}
                    disabled={page >= pages}
                  >
                    Next <ArrowRight size={17} />
                  </Action>
                </div>
              )}
            </>
          )}
        </QueryState>
      )}
    </div>
  );
}
