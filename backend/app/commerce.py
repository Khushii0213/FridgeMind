from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .commerce_models import CartItem, GroceryProduct, Order, OrderItem, OrderVendor, Review, ShoppingCart, Vendor, VendorListing
from .core import get_user, require_household
from .database import get_db
from .models import Household, User

commerce_router = APIRouter(prefix='/api', tags=['Marketplace'])
CATEGORIES = ('Fruits', 'Vegetables', 'Dairy', 'Bakery', 'Beverages', 'Grains and pulses', 'Packaged food', 'Household essentials')
DELIVERY_FEES = {'standard': Decimal(0), 'priority': Decimal(25)}
STATUSES = ('confirmed', 'preparing', 'out_for_delivery', 'delivered', 'cancelled')
rank_explanation = 'Best Value combines normalized delivered price (55%), vendor rating (25%), and delivery estimate (20%). Equal scores favor listings with more reviews.'


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')


class AddCart(Input):
    listing_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=99)


class SwitchListing(Input):
    listing_id: int = Field(gt=0)


class SetQuantity(Input):
    quantity: int = Field(ge=1, le=99)


class Checkout(Input):
    address: str = Field(min_length=8, max_length=500)
    delivery_option: Literal['standard', 'priority']
    payment_method: Literal['simulated'] = 'simulated'


class VendorInput(Input):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default='', max_length=3000)
    delivery_fee: Decimal = Field(ge=0, le=10000, max_digits=10, decimal_places=2)
    eta_min: int = Field(ge=5, le=240)
    eta_max: int = Field(ge=5, le=240)

    @model_validator(mode='after')
    def eta_range(self):
        if self.eta_max < self.eta_min:
            raise ValueError('Latest delivery estimate must be after the earliest estimate.')
        return self


class ListingInput(Input):
    name: str = Field(min_length=2, max_length=120)
    category: Literal['Fruits', 'Vegetables', 'Dairy', 'Bakery', 'Beverages', 'Grains and pulses', 'Packaged food', 'Household essentials']
    unit: str = Field(min_length=1, max_length=55)
    description: str = Field(default='', max_length=3000)
    image_url: str = Field(default='', max_length=500, pattern=r'^$|^https://[^\s]+$|^/market/[a-z-]+\.webp$')
    price: Decimal = Field(gt=0, le=100000, max_digits=10, decimal_places=2)
    stock: int = Field(ge=0, le=100000)
    available: bool = True
    offer: str = Field(default='', max_length=120)
    offer_price: Decimal | None = Field(default=None, gt=0, le=100000, max_digits=10, decimal_places=2)

    @model_validator(mode='after')
    def offer_below_price(self):
        if self.offer_price is not None and self.offer_price > self.price:
            raise ValueError('The offer price must be at most the regular price.')
        return self


class OrderStatusInput(Input):
    status: Literal['confirmed', 'preparing', 'out_for_delivery', 'delivered', 'cancelled']


class ReviewInput(Input):
    order_vendor_id: int = Field(gt=0)
    rating: int = Field(ge=1, le=5)
    body: str = Field(default='', max_length=1000)


def _amount(value):
    return float(value or 0)


def _name_key(name):
    return ' '.join(name.casefold().split())


def _lookup_product(db, payload):
    key = _name_key(payload.name)
    product = db.scalar(select(GroceryProduct).where(
        GroceryProduct.name_key == key, GroceryProduct.category == payload.category, GroceryProduct.unit == payload.unit,
    ))
    if product is None:
        product = GroceryProduct(name=payload.name, name_key=key, category=payload.category, unit=payload.unit,
                                 description=payload.description, image_url=payload.image_url)
        db.add(product)
        db.flush()
    return product


def _vendor_map(db, ids):
    if not ids:
        return {}
    return {vendor.id: vendor for vendor in db.scalars(select(Vendor).where(Vendor.id.in_(ids)))}


def _rating_map(db, ids):
    if not ids:
        return {}
    rows = db.execute(select(Review.vendor_id, func.avg(Review.rating), func.count(Review.id)).where(
        Review.vendor_id.in_(ids),
    ).group_by(Review.vendor_id))
    return {vendor_id: (round(float(avg), 2), count) for vendor_id, avg, count in rows}


def _vendor_data(vendor, rating):
    return {
        'id': vendor.id, 'name': vendor.name, 'description': vendor.description, 'delivery_fee': _amount(vendor.delivery_fee),
        'eta_min': vendor.eta_min, 'eta_max': vendor.eta_max, 'distance_km': vendor.distance_km, 'demo': vendor.demo,
        'rating': rating[0], 'review_count': rating[1],
    }


def _listing_data(listing, product, vendor, rating):
    data = _vendor_data(vendor, rating)
    return {
        'id': listing.id, 'product_id': product.id, 'product_name': product.name, 'name': product.name,
        'category': product.category, 'unit': product.unit, 'description': product.description, 'image_url': product.image_url,
        'price': _amount(listing.offer_price or listing.price), 'list_price': _amount(listing.price),
        'offer_price': _amount(listing.offer_price) if listing.offer_price is not None else None,
        'stock': listing.stock, 'available': listing.available and listing.stock > 0, 'enabled': listing.available,
        'offer': listing.offer, 'tags': [], 'vendor_id': vendor.id, 'vendor_name': vendor.name,
        **{key: data[key] for key in ('delivery_fee', 'eta_min', 'eta_max', 'distance_km', 'rating', 'review_count', 'demo')},
    }


def _product_data(product, price, listings):
    return {
        'id': product.id, 'name': product.name, 'category': product.category, 'description': product.description,
        'unit': product.unit, 'image_url': product.image_url, 'price': _amount(price), 'listing_count': listings,
    }


def _listing_rows(db, **conditions):
    query = select(VendorListing, GroceryProduct, Vendor).join(GroceryProduct).join(Vendor)
    for key, value in conditions.items():
        query = query.where(getattr(VendorListing, key) == value)
    rows = list(db.execute(query.order_by(VendorListing.id)))
    ratings = _rating_map(db, {row.Vendor.id for row in rows})
    return [_listing_data(listing, product, vendor, ratings.get(vendor.id, (0, 0))) for listing, product, vendor in rows]


def _normalize(value, values):
    lower, upper = min(values), max(values)
    return (value - lower) / (upper - lower) if upper > lower else 0.5


def compare_listings(listings):
    available = [listing for listing in listings if listing['available']]
    if not available:
        return listings
    delivered_prices = [row['price'] + row['delivery_fee'] for row in available]
    ratings = [row['rating'] for row in available]
    estimates = [(row['eta_min'] + row['eta_max']) / 2 for row in available]
    for listing, delivered, rating, estimate in zip(available, delivered_prices, ratings, estimates):
        listing['value_score'] = round(100 * (
            0.55 * (1 - _normalize(delivered, delivered_prices))
            + 0.25 * _normalize(rating, ratings)
            + 0.20 * (1 - _normalize(estimate, estimates))
        ), 2)
    cheapest = min(available, key=lambda row: (row['price'] + row['delivery_fee'], -row['rating'], row['id']))
    best_rated = max(available, key=lambda row: (row['rating'], row['review_count'], -row['id']))
    best_value = max(available, key=lambda row: (row['value_score'], row['review_count'], -row['id']))
    cheapest['tags'].append('Cheapest')
    best_rated['tags'].append('Best Rated')
    best_value['tags'].append('Best Value')
    return sorted(listings, key=lambda row: (not row['available'], -row.get('value_score', 0), row['vendor_name']))


def _market_query(db, q='', category=None, available_only=False, min_price=None, max_price=None):
    effective_price = func.coalesce(VendorListing.offer_price, VendorListing.price)
    query = (
        select(GroceryProduct, func.min(effective_price).label('price'), func.count(VendorListing.id).label('listing_count'))
        .join(VendorListing).group_by(GroceryProduct.id)
    )
    if q.strip():
        search = '%' + re.sub(r'([%_\\])', r'\\\1', q.strip()) + '%'
        query = query.where(or_(GroceryProduct.name.ilike(search, escape='\\'), GroceryProduct.description.ilike(search, escape='\\')))
    if category and category.casefold() != 'all':
        query = query.where(func.lower(GroceryProduct.category) == category.casefold())
    if available_only:
        query = query.where(VendorListing.available.is_(True), VendorListing.stock > 0)
    if min_price is not None:
        query = query.where(effective_price >= min_price)
    if max_price is not None:
        query = query.where(effective_price <= max_price)
    return query


@commerce_router.get('/marketplace')
def marketplace(
    q: str = Query('', max_length=100),
    category: str | None = None,
    sort: Literal['featured', 'price', 'price_asc', 'price_desc', 'name'] = 'featured',
    available_only: bool = False,
    min_price: Decimal | None = Query(None, ge=0),
    max_price: Decimal | None = Query(None, ge=0),
    page: int = Query(1, ge=1),
    page_size: int = Query(16, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(get_user),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, 'Maximum price must be at least the minimum price.')
    query = _market_query(db, q, category, available_only, min_price, max_price)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    ordering = {'featured': GroceryProduct.id, 'price': 'price', 'price_asc': 'price',
                'price_desc': func.min(func.coalesce(VendorListing.offer_price, VendorListing.price)).desc(),
                'name': GroceryProduct.name}
    rows = db.execute(query.order_by(ordering[sort], GroceryProduct.id).offset((page - 1) * page_size).limit(page_size))
    return {'items': [_product_data(*row) for row in rows], 'categories': CATEGORIES, 'total': total,
            'page': page, 'page_size': page_size, 'demo': True}


@commerce_router.get('/marketplace/{product_id}')
def product_detail(product_id: int, db: Session = Depends(get_db), _user: User = Depends(get_user)):
    product = db.get(GroceryProduct, product_id)
    if not product:
        raise HTTPException(404, 'Product not found.')
    listings = compare_listings(_listing_rows(db, product_id=product.id))
    if not listings:
        raise HTTPException(404, 'This product has no listings.')
    return {**_product_data(product, min(row['price'] for row in listings), len(listings)),
            'listings': listings, 'rank_explanation': rank_explanation}


def _lock_household(db, household_id):
    db.scalar(select(Household.id).where(Household.id == household_id).with_for_update())


def _cart_for_user(db, user, *, create=False):
    household_id = require_household(user)
    cart = db.scalar(select(ShoppingCart).where(ShoppingCart.household_id == household_id))
    if cart is None and create:
        cart = ShoppingCart(household_id=household_id)
        db.add(cart)
        db.flush()
    return cart


def _cart_lines(db, cart_id):
    return list(db.execute(select(CartItem, VendorListing, GroceryProduct, Vendor).join(
        VendorListing, CartItem.listing_id == VendorListing.id,
    ).join(GroceryProduct, VendorListing.product_id == GroceryProduct.id).join(
        Vendor, VendorListing.vendor_id == Vendor.id,
    ).where(CartItem.cart_id == cart_id).order_by(Vendor.id, CartItem.id)))


def _cart_summary(db, cart):
    rows = _cart_lines(db, cart.id) if cart else []
    ratings = _rating_map(db, {row.Vendor.id for row in rows})
    groups = {}
    subtotal = delivery = savings = Decimal(0)
    item_count = 0
    for item, listing, product, vendor in rows:
        if vendor.id not in groups:
            delivery += vendor.delivery_fee
            groups[vendor.id] = {'vendor_id': vendor.id, 'vendor_name': vendor.name, 'delivery_fee': _amount(vendor.delivery_fee),
                                 'subtotal': Decimal(0), 'items': [], 'demo': vendor.demo}
        unit_price = listing.offer_price or listing.price
        line_total = unit_price * item.quantity
        line = _listing_data(listing, product, vendor, ratings.get(vendor.id, (0, 0)))
        all_options = compare_listings(_listing_rows(db, product_id=product.id))
        alternatives = [row for row in all_options if row['id'] != listing.id and row['available'] and row['stock'] >= item.quantity]
        groups[vendor.id]['items'].append({**line, 'cart_item_id': item.id, 'quantity': item.quantity,
                                         'line_total': _amount(line_total), 'alternatives': alternatives})
        groups[vendor.id]['subtotal'] += line_total
        subtotal += line_total
        savings += (listing.price - unit_price) * item.quantity
        item_count += item.quantity
    for group in groups.values():
        group['subtotal'] = _amount(group['subtotal'])
    return {'groups': list(groups.values()), 'subtotal': _amount(subtotal), 'delivery': _amount(delivery),
            'total': _amount(subtotal + delivery), 'savings': _amount(savings), 'item_count': item_count,
            'delivery_options': [{'id': key, 'fee': _amount(value)} for key, value in DELIVERY_FEES.items()]}


@commerce_router.get('/cart')
def get_cart(db: Session = Depends(get_db), user: User = Depends(get_user)):
    return _cart_summary(db, _cart_for_user(db, user))


def _listing_for_sale(db, listing_id, quantity):
    listing = db.scalar(select(VendorListing).where(VendorListing.id == listing_id).with_for_update())
    if not listing:
        raise HTTPException(404, 'Listing not found.')
    if not listing.available or listing.stock < quantity:
        raise HTTPException(409, 'This listing does not have enough available stock.')
    return listing


@commerce_router.post('/cart/items')
def add_cart_item(payload: AddCart, db: Session = Depends(get_db), user: User = Depends(get_user)):
    _lock_household(db, require_household(user))
    cart = _cart_for_user(db, user, create=True)
    item = db.scalar(select(CartItem).where(CartItem.cart_id == cart.id, CartItem.listing_id == payload.listing_id))
    quantity = payload.quantity + (item.quantity if item else 0)
    if quantity > 99:
        raise HTTPException(422, 'A cart line is limited to 99 units.')
    _listing_for_sale(db, payload.listing_id, quantity)
    if item:
        item.quantity = quantity
    else:
        db.add(CartItem(cart_id=cart.id, listing_id=payload.listing_id, quantity=quantity))
    db.commit()
    return _cart_summary(db, cart)


def _cart_item(db, user, item_id):
    _lock_household(db, require_household(user))
    cart = _cart_for_user(db, user)
    item = db.scalar(select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart.id)) if cart else None
    if not item:
        raise HTTPException(404, 'Cart item not found.')
    return cart, item


@commerce_router.patch('/cart/items/{item_id}')
def update_cart_item(item_id: int, payload: SetQuantity, db: Session = Depends(get_db), user: User = Depends(get_user)):
    cart, item = _cart_item(db, user, item_id)
    _listing_for_sale(db, item.listing_id, payload.quantity)
    item.quantity = payload.quantity
    db.commit()
    return _cart_summary(db, cart)


@commerce_router.post('/cart/items/{item_id}/switch')
def switch_cart_vendor(item_id: int, payload: SwitchListing, db: Session = Depends(get_db), user: User = Depends(get_user)):
    cart, item = _cart_item(db, user, item_id)
    if item.listing_id == payload.listing_id:
        return _cart_summary(db, cart)
    original = db.get(VendorListing, item.listing_id)
    existing = db.scalar(select(CartItem).where(CartItem.cart_id == cart.id, CartItem.listing_id == payload.listing_id))
    quantity = item.quantity + (existing.quantity if existing else 0)
    if quantity > 99:
        raise HTTPException(422, 'A cart line is limited to 99 units.')
    replacement = _listing_for_sale(db, payload.listing_id, quantity)
    if not original or original.product_id != replacement.product_id:
        raise HTTPException(422, 'Choose another vendor for the same product.')
    if existing:
        existing.quantity = quantity
        db.delete(item)
    else:
        item.listing_id = replacement.id
    db.commit()
    return _cart_summary(db, cart)


@commerce_router.delete('/cart/items/{item_id}')
def remove_cart_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(get_user)):
    cart, item = _cart_item(db, user, item_id)
    db.delete(item)
    db.commit()
    return _cart_summary(db, cart)


def _order_item_data(item):
    return {'id': item.id, 'product_id': item.product_id, 'listing_id': item.listing_id,
            'product_name': item.product_name, 'vendor_name': item.vendor_name, 'quantity': item.quantity,
            'price': _amount(item.price), 'unit': item.unit, 'line_total': _amount(item.quantity * item.price)}


def _order_data(db, order, owned_vendor_id=None, reviewer_id=None):
    query = select(OrderVendor).where(OrderVendor.order_id == order.id).order_by(OrderVendor.id)
    if owned_vendor_id is not None:
        query = query.where(OrderVendor.vendor_id == owned_vendor_id)
    groups = list(db.scalars(query))
    status_values = {group.status for group in groups}
    reviewed = set(db.scalars(select(Review.order_vendor_id).where(
        Review.reviewer_id == reviewer_id, Review.order_vendor_id.in_([group.id for group in groups]),
    ))) if reviewer_id is not None else set()
    status = next(iter(status_values)) if len(status_values) == 1 else 'partially_updated'
    lines = list(db.scalars(select(OrderItem).where(OrderItem.order_vendor_id.in_([group.id for group in groups])).order_by(OrderItem.id)))
    subtotal = sum((line.price * line.quantity for line in lines), Decimal(0))
    delivery = sum((group.delivery for group in groups), Decimal(0))
    savings = sum((line.savings * line.quantity for line in lines), Decimal(0))
    return {'id': order.id, 'status': status, 'created_at': order.created_at, 'subtotal': _amount(subtotal),
            'delivery': _amount(delivery), 'total': _amount(subtotal + delivery), 'savings': _amount(savings),
            'address': order.address, 'payment_method': order.payment_method, 'simulated': True, 'delivery_option': order.delivery_option,
            'items': [_order_item_data(line) for line in lines],
            'vendors': [{'id': group.id, 'vendor_id': group.vendor_id, 'vendor_name': group.vendor_name, 'status': group.status,
                         'reviewed': group.id in reviewed} for group in groups]}


@commerce_router.post('/cart/checkout', status_code=201)
def checkout(payload: Checkout, db: Session = Depends(get_db), user: User = Depends(get_user)):
    _lock_household(db, require_household(user))
    cart = _cart_for_user(db, user)
    rows = _cart_lines(db, cart.id) if cart else []
    if not rows:
        raise HTTPException(409, 'Add at least one item before checkout.')
    locked = {
        listing_id: _listing_for_sale(db, listing_id, quantity)
        for listing_id, quantity in sorted((row.VendorListing.id, row.CartItem.quantity) for row in rows)
    }
    vendors = {row.Vendor.id: row.Vendor for row in rows}
    delivery_costs = {vendor.id: vendor.delivery_fee + DELIVERY_FEES[payload.delivery_option] for vendor in vendors.values()}
    delivery = sum(delivery_costs.values(), Decimal(0))
    subtotal = sum((row.CartItem.quantity * (locked[row.VendorListing.id].offer_price or locked[row.VendorListing.id].price)
                    for row in rows), Decimal(0))
    savings = sum((row.CartItem.quantity * (listing.price - (listing.offer_price or listing.price))
                   for row in rows for listing in [locked[row.VendorListing.id]]), Decimal(0))
    order = Order(household_id=user.household_id, address=payload.address, delivery_option=payload.delivery_option,
                  payment_method='simulated', subtotal=subtotal, delivery=delivery, total=subtotal + delivery, savings=savings)
    db.add(order)
    db.flush()
    groups = {vendor.id: OrderVendor(order_id=order.id, vendor_id=vendor.id, vendor_name=vendor.name,
                                    delivery=delivery_costs[vendor.id], status='confirmed') for vendor in vendors.values()}
    db.add_all(groups.values())
    db.flush()
    for item, row_listing, product, vendor in rows:
        listing = locked[row_listing.id]
        unit_price = listing.offer_price or listing.price
        db.add(OrderItem(order_vendor_id=groups[vendor.id].id, product_id=product.id, listing_id=listing.id,
                         product_name=product.name, vendor_name=vendor.name, unit=product.unit, quantity=item.quantity,
                         price=unit_price, savings=listing.price - unit_price))
        listing.stock -= item.quantity
        db.delete(item)
    db.commit()
    return _order_data(db, order)


@commerce_router.get('/orders')
def orders(page: int = Query(1, ge=1), db: Session = Depends(get_db), user: User = Depends(get_user)):
    query = select(Order).where(Order.household_id == require_household(user)).order_by(Order.created_at.desc()).offset((page - 1) * 40).limit(40)
    return [_order_data(db, order, reviewer_id=user.id) for order in db.scalars(query)]


@commerce_router.get('/orders/{order_id}')
def get_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_user)):
    order = db.scalar(select(Order).where(Order.id == order_id, Order.household_id == require_household(user)))
    if not order:
        raise HTTPException(404, 'Order not found.')
    return _order_data(db, order, reviewer_id=user.id)


@commerce_router.post('/vendors/reviews', status_code=201)
def add_review(payload: ReviewInput, db: Session = Depends(get_db), user: User = Depends(get_user)):
    group = db.scalar(select(OrderVendor).join(Order).where(
        OrderVendor.id == payload.order_vendor_id, Order.household_id == require_household(user),
    ).with_for_update())
    if not group or not group.vendor_id:
        raise HTTPException(404, 'Vendor order not found.')
    if group.status != 'delivered':
        raise HTTPException(409, 'Feedback opens when the order is delivered.')
    review = db.scalar(select(Review).where(Review.order_vendor_id == group.id, Review.reviewer_id == user.id))
    if review is None:
        review = Review(order_vendor_id=group.id, vendor_id=group.vendor_id, reviewer_id=user.id,
                        reviewer_name=getattr(user, 'name', 'Household customer'))
        db.add(review)
    review.rating = payload.rating
    review.body = payload.body
    db.commit()
    return _review_data(review)


def _review_data(review):
    return {'id': review.id, 'rating': review.rating, 'body': review.body,
            'reviewer_name': review.reviewer_name, 'created_at': review.created_at}


def _owned_vendor(db, user, *, required=True):
    if user.role != 'vendor':
        raise HTTPException(403, 'A vendor account is required.')
    vendor = db.scalar(select(Vendor).where(Vendor.owner_id == user.id))
    if required and not vendor:
        raise HTTPException(409, 'Create a vendor profile to continue.')
    return vendor


def _vendor_state(db, vendor):
    if not vendor:
        return {'profile': None, 'listings': [], 'orders': [], 'reviews': [], 'analytics': {'orders': 0, 'revenue': 0, 'units_sold': 0, 'series': []}}
    rating = _rating_map(db, {vendor.id}).get(vendor.id, (0, 0))
    query = select(Order).join(OrderVendor).where(OrderVendor.vendor_id == vendor.id).order_by(Order.created_at.desc())
    orders = [_order_data(db, order, vendor.id) for order in db.scalars(query.limit(100))]
    reviews = db.scalars(select(Review).where(Review.vendor_id == vendor.id).order_by(Review.created_at.desc()).limit(100))
    active_orders = [order for order in orders if order['status'] != 'cancelled']
    monthly = defaultdict(float)
    for order in active_orders:
        monthly[order['created_at'].strftime('%Y-%m')] += order['subtotal']
    return {'profile': _vendor_data(vendor, rating), 'listings': _listing_rows(db, vendor_id=vendor.id), 'orders': orders,
            'reviews': [_review_data(review) for review in reviews],
            'analytics': {'orders': len(active_orders), 'revenue': round(sum(order['subtotal'] for order in active_orders), 2),
                          'units_sold': sum(item['quantity'] for order in active_orders for item in order['items']),
                          'series': [{'name': month, 'value': round(value, 2)} for month, value in sorted(monthly.items())]}}


@commerce_router.get('/vendors/me')
def vendor_dashboard(db: Session = Depends(get_db), user: User = Depends(get_user)):
    return _vendor_state(db, _owned_vendor(db, user, required=False))


@commerce_router.patch('/vendors/me')
def save_vendor_profile(payload: VendorInput, db: Session = Depends(get_db), user: User = Depends(get_user)):
    vendor = _owned_vendor(db, user, required=False)
    if vendor is None:
        vendor = Vendor(owner_id=user.id)
        db.add(vendor)
    for key, value in payload.model_dump().items():
        setattr(vendor, key, value)
    db.commit()
    return _vendor_state(db, vendor)


def _owned_listing(db, vendor, listing_id):
    listing = db.scalar(select(VendorListing).where(VendorListing.vendor_id == vendor.id, VendorListing.id == listing_id).with_for_update())
    if listing is None:
        raise HTTPException(404, 'Listing not found.')
    return listing


def _write_listing(db, vendor, payload, listing=None):
    product = _lookup_product(db, payload)
    duplicate = db.scalar(select(VendorListing).where(VendorListing.vendor_id == vendor.id, VendorListing.product_id == product.id))
    if duplicate and (listing is None or duplicate.id != listing.id):
        raise HTTPException(409, 'Your catalog already has a listing for this product.')
    if listing is None:
        listing = VendorListing(vendor_id=vendor.id)
        db.add(listing)
    elif listing.product_id == product.id:
        other_vendor = db.scalar(select(VendorListing.id).where(VendorListing.product_id == product.id,
                                 VendorListing.vendor_id != vendor.id).limit(1))
        if other_vendor is None:
            product.description = payload.description
            product.image_url = payload.image_url
    listing.product_id = product.id
    for key in ('price', 'stock', 'available', 'offer', 'offer_price'):
        setattr(listing, key, getattr(payload, key))
    db.flush()
    listing_id = listing.id
    db.commit()
    return _listing_rows(db, id=listing_id)[0]


@commerce_router.post('/vendors/me/listings', status_code=201)
def create_listing(payload: ListingInput, db: Session = Depends(get_db), user: User = Depends(get_user)):
    return _write_listing(db, _owned_vendor(db, user), payload)


@commerce_router.patch('/vendors/me/listings/{listing_id}')
def edit_listing(listing_id: int, payload: ListingInput, db: Session = Depends(get_db), user: User = Depends(get_user)):
    vendor = _owned_vendor(db, user)
    return _write_listing(db, vendor, payload, _owned_listing(db, vendor, listing_id))


@commerce_router.delete('/vendors/me/listings/{listing_id}', status_code=204)
def delete_listing(listing_id: int, db: Session = Depends(get_db), user: User = Depends(get_user)):
    db.delete(_owned_listing(db, _owned_vendor(db, user), listing_id))
    db.commit()


@commerce_router.patch('/vendors/me/orders/{order_id}')
def set_vendor_order_status(order_id: int, payload: OrderStatusInput, db: Session = Depends(get_db), user: User = Depends(get_user)):
    vendor = _owned_vendor(db, user)
    group = db.scalar(select(OrderVendor).where(OrderVendor.order_id == order_id, OrderVendor.vendor_id == vendor.id).with_for_update())
    if not group:
        raise HTTPException(404, 'Order not found.')
    previous = group.status
    if payload.status != previous:
        if previous in {'delivered', 'cancelled'} or (payload.status != 'cancelled' and STATUSES.index(payload.status) < STATUSES.index(previous)):
            raise HTTPException(409, 'This status change is unavailable for the current order.')
        if payload.status == 'cancelled':
            lines = list(db.scalars(select(OrderItem).where(OrderItem.order_vendor_id == group.id, OrderItem.listing_id.is_not(None)).order_by(OrderItem.listing_id)))
            for item in lines:
                listing = db.scalar(select(VendorListing).where(VendorListing.id == item.listing_id).with_for_update())
                if listing:
                    listing.stock += item.quantity
        group.status = payload.status
        db.commit()
    return _order_data(db, db.get(Order, order_id), vendor.id)


def spending_stats(db, household_id):
    groups = list(db.execute(select(OrderVendor.id, OrderVendor.delivery).join(Order).where(
        Order.household_id == household_id, OrderVendor.status != 'cancelled',
    )))
    lines = db.execute(select(OrderItem.price, OrderItem.quantity, OrderItem.savings).where(
        OrderItem.order_vendor_id.in_([group.id for group in groups]),
    ))
    spending = sum((group.delivery for group in groups), Decimal(0))
    savings = Decimal(0)
    for price, quantity, line_savings in lines:
        spending += price * quantity
        savings += line_savings * quantity
    return {'spending': _amount(spending), 'savings': _amount(savings)}


def commerce_analytics(db, household_id, start=None, end=None, product=None):
    query = select(Order.created_at, OrderVendor.id, OrderVendor.delivery, OrderItem.product_name,
                   OrderItem.price, OrderItem.quantity).join(
        OrderVendor, OrderVendor.order_id == Order.id,
    ).join(OrderItem, OrderItem.order_vendor_id == OrderVendor.id).where(
        Order.household_id == household_id, OrderVendor.status != 'cancelled',
    )
    if start:
        query = query.where(Order.created_at >= datetime.combine(start, time.min, timezone.utc))
    if end:
        query = query.where(Order.created_at < datetime.combine(end + timedelta(days=1), time.min, timezone.utc))
    if product:
        query = query.where(func.lower(OrderItem.product_name) == product.casefold())
    buckets = defaultdict(Decimal)
    seen_groups = set()
    for created, group_id, delivery, _name, price, quantity in db.execute(query):
        month = created.strftime('%Y-%m')
        buckets[month] += price * quantity
        if group_id not in seen_groups and not product:
            buckets[month] += delivery
        seen_groups.add(group_id)
    vendor_query = select(Vendor.name, func.avg(func.coalesce(VendorListing.offer_price, VendorListing.price))).join(
        VendorListing, VendorListing.vendor_id == Vendor.id,
    ).join(GroceryProduct, GroceryProduct.id == VendorListing.product_id).where(VendorListing.available.is_(True), VendorListing.stock > 0)
    if product:
        vendor_query = vendor_query.where(GroceryProduct.name_key == _name_key(product))
    vendors = db.execute(vendor_query.group_by(Vendor.id).order_by(Vendor.name))
    return {'spending': [{'name': month, 'value': _amount(value)} for month, value in sorted(buckets.items())],
            'vendors': [{'name': name, 'value': round(_amount(value), 2)} for name, value in vendors]}


DEMO_PRODUCTS = (
    ('Apples', 'Fruits', '500 g', 'apples', 105, 'Crisp orchard apples with a sweet-tart finish.'),
    ('Bananas', 'Fruits', '6 pcs', 'bananas', 58, 'A bunch of ripe bananas for breakfast and smoothies.'),
    ('Oranges', 'Fruits', '500 g', 'oranges', 95, 'Juicy oranges for snacking and squeezing.'),
    ('Tomatoes', 'Vegetables', '500 g', 'tomatoes', 45, 'Ripe vine tomatoes for salads, curries, and sauces.'),
    ('Carrots', 'Vegetables', '500 g', 'carrots', 56, 'Crunchy carrots with a naturally sweet flavor.'),
    ('Cucumber', 'Vegetables', '500 g', 'cucumber', 42, 'Firm, mild cucumbers for salads and cool sides.'),
    ('Milk', 'Dairy', '1 L', 'milk', 73, 'Pasteurized toned milk for everyday use.'),
    ('Eggs', 'Dairy', '6 pcs', 'eggs', 96, 'A half dozen eggs in a protective carton.'),
    ('Whole Wheat Bread', 'Bakery', '400 g', 'bread', 65, 'Sliced whole wheat loaf for toast and sandwiches.'),
    ('Greek Yogurt', 'Dairy', '400 g', 'yogurt', 165, 'Plain, strained yogurt with a creamy texture.'),
    ('Cheddar Cheese', 'Dairy', '200 g', 'cheese', 220, 'Mature cheddar for grating, slicing, and melting.'),
    ('Orange Juice', 'Beverages', '1 L', 'orange-juice', 145, 'Orange juice for a bright breakfast drink.'),
    ('Basmati Rice', 'Grains and pulses', '1 kg', 'rice', 185, 'Fragrant, long-grain basmati rice.'),
    ('Red Lentils', 'Grains and pulses', '500 g', 'lentils', 129, 'Split red lentils for dal, soups, and stews.'),
    ('Penne Pasta', 'Packaged food', '500 g', 'pasta', 145, 'Durum wheat penne that holds thick sauces.'),
    ('Olive Oil', 'Packaged food', '500 mL', 'olive-oil', 449, 'Extra virgin olive oil for dressing and cooking.'),
    ('Paper Towels', 'Household essentials', '2 rolls', 'paper-towels', 169, 'Absorbent paper towels for daily kitchen cleanup.'),
    ('Spinach', 'Vegetables', '250 g', 'spinach', 55, 'Tender spinach leaves for salads, dals, and stir-fries.'),
    ('Broccoli', 'Vegetables', '300 g', 'broccoli', 75, 'A fresh head of broccoli for roasting or steaming.'),
    ('Bell Pepper', 'Vegetables', '250 g', 'bell-pepper', 69, 'Sweet mixed bell peppers for roasting and sautéing.'),
    ('Avocado', 'Fruits', '2 pcs', 'avocado', 165, 'Two buttery avocados for toast, dips, and salads.'),
    ('Mixed Berries', 'Fruits', '200 g', 'berries', 199, 'A colorful mix for yogurt bowls and desserts.'),
)


def seed_commerce(db, demo_vendor_user_id, demo_household_id):
    demo_vendor = db.scalar(select(Vendor).where(Vendor.owner_id == demo_vendor_user_id))
    if demo_vendor is None:
        listings = _seed_demo_catalog(db, demo_vendor_user_id)
    else:
        listings = {
            product.name_key: (listing, product)
            for listing, product in db.execute(select(VendorListing, GroceryProduct).join(GroceryProduct).where(
                VendorListing.vendor_id == demo_vendor.id,
            ))
        }
    vendor = db.scalar(select(Vendor).where(Vendor.owner_id == demo_vendor_user_id))
    if db.scalar(select(Order.id).where(Order.household_id == demo_household_id).limit(1)) is not None:
        return
    for days_ago, indices in ((82, (5, 8, 0)), (62, (11, 12, 4)), (36, (4, 5, 18)), (18, (0, 3, 6)), (5, (7, 9, 17))):
        order_listings = [
            listings[_name_key(DEMO_PRODUCTS[i][0])] for i in indices
            if _name_key(DEMO_PRODUCTS[i][0]) in listings
        ]
        if not order_listings:
            continue
        fee = vendor.delivery_fee
        subtotal = sum((listing.offer_price or listing.price for listing, _ in order_listings), Decimal(0))
        savings = sum((listing.price - (listing.offer_price or listing.price) for listing, _ in order_listings), Decimal(0))
        order = Order(household_id=demo_household_id, subtotal=subtotal, delivery=fee, total=subtotal + fee,
                      savings=savings, address='FridgeMind demonstration household', delivery_option='standard',
                      created_at=datetime.now(timezone.utc) - timedelta(days=days_ago))
        db.add(order)
        db.flush()
        group = OrderVendor(order_id=order.id, vendor_id=vendor.id, vendor_name=vendor.name, delivery=fee, status='delivered')
        db.add(group)
        db.flush()
        db.add_all(OrderItem(order_vendor_id=group.id, product_id=product.id, listing_id=listing.id,
                            product_name=product.name, vendor_name=vendor.name, unit=product.unit,
                            quantity=1, price=listing.offer_price or listing.price,
                            savings=listing.price - (listing.offer_price or listing.price)) for listing, product in order_listings)


def _seed_demo_catalog(db, demo_vendor_user_id):
    vendors = [
        Vendor(owner_id=demo_vendor_user_id, name='Harvest Basket', description='Neighborhood produce, pantry staples, and dairy.',
               delivery_fee=Decimal(25), eta_min=20, eta_max=30, demo=True),
        Vendor(name='Greenleaf Market', description='Specialty produce and kitchen staples.', delivery_fee=Decimal(15),
               eta_min=35, eta_max=50, demo=True),
        Vendor(name='Pantry Express', description='A quick stop for everyday groceries.', delivery_fee=Decimal(35),
               eta_min=12, eta_max=22, demo=True),
    ]
    db.add_all(vendors)
    db.flush()
    for index, vendor in enumerate(vendors):
        reviews = (
            ('Meera', 5, 'The vegetables arrived in good condition.'),
            ('Arjun', 4 + index % 2, 'Clear delivery estimates and easy ordering.'),
            ('Nisha', 4 if index == 2 else 5, 'A good selection of everyday staples.'),
            ('Dev', 5 if index == 2 else 4, 'Packaged carefully for the trip.'),
            ('Asha', 4 if index == 0 else 5, 'Good availability for a weekly shop.'),
        )
        db.add_all(Review(vendor_id=vendor.id, reviewer_name=name, rating=rating, body=body) for name, rating, body in reviews)
    listings = {}
    for index, (name, category, unit, slug, base, description) in enumerate(DEMO_PRODUCTS):
        product = _lookup_product(db, ListingInput(name=name, category=category, unit=unit, description=description,
                                                   image_url=f'/market/{slug}.webp', price=base, stock=0))
        for vi, vendor in enumerate(vendors):
            if vi == 2 and index % 5 == 4:
                continue
            price = Decimal(base + [2, -4, 7][vi] + ((index + vi * 2) % 7))
            has_offer = (index + vi) % 6 == 0
            listing = VendorListing(vendor_id=vendor.id, product_id=product.id, price=price,
                                    stock=0 if (index + vi * 2) % 19 == 15 else 12 + index * 3 + vi * 6, available=True,
                                    offer='Weekly basket offer' if has_offer else '', offer_price=price - Decimal(8) if has_offer else None)
            db.add(listing)
            if vi == 0:
                listings[product.name_key] = (listing, product)
    db.flush()
    return listings
