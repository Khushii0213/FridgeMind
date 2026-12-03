from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Vendor(Base):
    __tablename__ = 'vendors'
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default='')
    delivery_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    eta_min: Mapped[int] = mapped_column(Integer, default=25)
    eta_max: Mapped[int] = mapped_column(Integer, default=45)
    distance_km: Mapped[float | None]
    demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GroceryProduct(Base):
    __tablename__ = 'grocery_products'
    __table_args__ = (UniqueConstraint('name_key', 'category', 'unit'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    name_key: Mapped[str] = mapped_column(String(120), index=True)
    category: Mapped[str] = mapped_column(String(60), index=True)
    description: Mapped[str] = mapped_column(Text, default='')
    unit: Mapped[str] = mapped_column(String(55))
    image_url: Mapped[str] = mapped_column(Text, default='')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class VendorListing(Base):
    __tablename__ = 'vendor_listings'
    __table_args__ = (
        UniqueConstraint('vendor_id', 'product_id'),
        CheckConstraint('price > 0 AND stock >= 0'),
        CheckConstraint('offer_price IS NULL OR (offer_price > 0 AND offer_price <= price)'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey('vendors.id', ondelete='CASCADE'), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey('grocery_products.id', ondelete='RESTRICT'), index=True)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    stock: Mapped[int] = mapped_column(Integer)
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    offer: Mapped[str] = mapped_column(String(120), default='')
    offer_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Review(Base):
    __tablename__ = 'reviews'
    __table_args__ = (CheckConstraint('rating BETWEEN 1 AND 5'), UniqueConstraint('order_vendor_id', 'reviewer_id'))
    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey('vendors.id', ondelete='CASCADE'), index=True)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
    order_vendor_id: Mapped[int | None] = mapped_column(ForeignKey('order_vendors.id', ondelete='CASCADE'))
    rating: Mapped[int]
    body: Mapped[str] = mapped_column(Text, default='')
    reviewer_name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ShoppingCart(Base):
    __tablename__ = 'shopping_carts'
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey('households.id', ondelete='CASCADE'), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CartItem(Base):
    __tablename__ = 'cart_items'
    __table_args__ = (UniqueConstraint('cart_id', 'listing_id'), CheckConstraint('quantity > 0'))
    id: Mapped[int] = mapped_column(primary_key=True)
    cart_id: Mapped[int] = mapped_column(ForeignKey('shopping_carts.id', ondelete='CASCADE'), index=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey('vendor_listings.id', ondelete='CASCADE'))
    quantity: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Order(Base):
    __tablename__ = 'orders'
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey('households.id', ondelete='CASCADE'), index=True)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    delivery: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    savings: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    address: Mapped[str] = mapped_column(Text)
    delivery_option: Mapped[str] = mapped_column(String(30))
    payment_method: Mapped[str] = mapped_column(String(30), default='simulated')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class OrderVendor(Base):
    __tablename__ = 'order_vendors'
    __table_args__ = (UniqueConstraint('order_id', 'vendor_id'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id', ondelete='CASCADE'), index=True)
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey('vendors.id', ondelete='SET NULL'), index=True)
    vendor_name: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(30), default='confirmed', index=True)
    delivery: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class OrderItem(Base):
    __tablename__ = 'order_items'
    __table_args__ = (CheckConstraint('quantity > 0'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    order_vendor_id: Mapped[int] = mapped_column(ForeignKey('order_vendors.id', ondelete='CASCADE'), index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey('grocery_products.id', ondelete='SET NULL'), index=True)
    listing_id: Mapped[int | None] = mapped_column(ForeignKey('vendor_listings.id', ondelete='SET NULL'))
    product_name: Mapped[str] = mapped_column(String(120))
    vendor_name: Mapped[str] = mapped_column(String(120))
    unit: Mapped[str] = mapped_column(String(55))
    quantity: Mapped[int]
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    savings: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
