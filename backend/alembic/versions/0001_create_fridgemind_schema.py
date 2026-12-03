"""Create FridgeMind schema.

Revision ID: 0001
Create Date: 2026-11-29 13:23:58.240385
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'grocery_products',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('name_key', sa.String(length=120), nullable=False),
        sa.Column('category', sa.String(length=60), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('unit', sa.String(length=55), nullable=False),
        sa.Column('image_url', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name_key', 'category', 'unit'),
    )
    op.create_index(op.f('ix_grocery_products_category'), 'grocery_products', ['category'], unique=False)
    op.create_index(op.f('ix_grocery_products_name_key'), 'grocery_products', ['name_key'], unique=False)
    op.create_table(
        'households',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_table(
        'product_categories',
        sa.Column('name', sa.String(length=40), nullable=False),
        sa.Column('shelf_life_days', sa.Integer(), nullable=True),
        sa.Column('storage', sa.String(length=40), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('name'),
    )
    op.create_table(
        'recipes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=160), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('cuisine', sa.String(length=40), nullable=False),
        sa.Column('difficulty', sa.String(length=20), nullable=False),
        sa.Column('minutes', sa.Integer(), nullable=False),
        sa.Column('diet', sa.String(length=40), nullable=False),
        sa.Column('tags', sa.JSON(), nullable=False),
        sa.Column('image', sa.String(length=250), nullable=False),
        sa.Column('instructions', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name'),
    )
    op.create_table(
        'cooking_history',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('household_id', sa.Integer(), nullable=False),
        sa.Column('recipe_id', sa.Integer(), nullable=False),
        sa.Column('deducted', sa.JSON(), nullable=False),
        sa.Column('missing', sa.JSON(), nullable=False),
        sa.Column('request_id', sa.String(length=100), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['recipe_id'], ['recipes.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('household_id', 'request_id'),
    )
    op.create_index(op.f('ix_cooking_history_household_id'), 'cooking_history', ['household_id'], unique=False)
    op.create_index(op.f('ix_cooking_history_recipe_id'), 'cooking_history', ['recipe_id'], unique=False)
    op.create_table(
        'inventory_products',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('household_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('category', sa.String(length=40), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=False),
        sa.Column('unit', sa.String(length=24), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=True),
        sa.Column('location', sa.String(length=80), nullable=False),
        sa.Column('purchase_date', sa.Date(), nullable=True),
        sa.Column('expiry_date', sa.Date(), nullable=True),
        sa.Column('opening_date', sa.Date(), nullable=True),
        sa.Column('date_source', sa.String(length=24), nullable=False),
        sa.Column('expiry_kind', sa.String(length=24), nullable=False),
        sa.Column('shelf_life_days', sa.Integer(), nullable=True),
        sa.Column('storage', sa.String(length=40), nullable=False),
        sa.Column('notes', sa.Text(), nullable=False),
        sa.Column('archived', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('confidence IS NULL OR (confidence >= 0 AND confidence <= 1)', name='valid_confidence'),
        sa.CheckConstraint('quantity >= 0', name='nonnegative_inventory'),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_inventory_household_name', 'inventory_products', ['household_id', 'name'], unique=False)
    op.create_index(op.f('ix_inventory_products_household_id'), 'inventory_products', ['household_id'], unique=False)
    op.create_table(
        'orders',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('household_id', sa.Integer(), nullable=False),
        sa.Column('subtotal', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('delivery', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('total', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('savings', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('address', sa.Text(), nullable=False),
        sa.Column('delivery_option', sa.String(length=30), nullable=False),
        sa.Column('payment_method', sa.String(length=30), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_orders_created_at'), 'orders', ['created_at'], unique=False)
    op.create_index(op.f('ix_orders_household_id'), 'orders', ['household_id'], unique=False)
    op.create_table(
        'recipe_ingredients',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('recipe_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=False),
        sa.Column('unit', sa.String(length=24), nullable=False),
        sa.Column('substitute', sa.String(length=120), nullable=False),
        sa.CheckConstraint('quantity > 0', name='positive_ingredient_quantity'),
        sa.ForeignKeyConstraint(['recipe_id'], ['recipes.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_recipe_ingredients_recipe_id'), 'recipe_ingredients', ['recipe_id'], unique=False)
    op.create_table(
        'refrigerators',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('household_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_refrigerators_household_id'), 'refrigerators', ['household_id'], unique=False)
    op.create_table(
        'shopping_carts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('household_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('household_id'),
    )
    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('household_id', sa.Integer(), nullable=True),
        sa.Column('email', sa.String(length=254), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('password_hash', sa.String(length=200), nullable=False),
        sa.Column('role', sa.String(length=15), nullable=False),
        sa.Column('preferences', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('customer', 'vendor')", name='valid_user_role'),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    op.create_index(op.f('ix_users_household_id'), 'users', ['household_id'], unique=False)
    op.create_table(
        'expiry_records',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('date', sa.Date(), nullable=True),
        sa.Column('source', sa.String(length=24), nullable=False),
        sa.Column('kind', sa.String(length=24), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['product_id'], ['inventory_products.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_expiry_records_product_id'), 'expiry_records', ['product_id'], unique=False)
    op.create_table(
        'freshness_alerts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=24), nullable=False),
        sa.Column('expiry_date', sa.Date(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['product_id'], ['inventory_products.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('product_id', 'status', 'expiry_date'),
    )
    op.create_index(op.f('ix_freshness_alerts_product_id'), 'freshness_alerts', ['product_id'], unique=False)
    op.create_table(
        'fridge_scans',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('household_id', sa.Integer(), nullable=False),
        sa.Column('refrigerator_id', sa.Integer(), nullable=False),
        sa.Column('filename', sa.String(length=160), nullable=False),
        sa.Column('storage_key', sa.String(length=80), nullable=False),
        sa.Column('width', sa.Integer(), nullable=False),
        sa.Column('height', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('demo', sa.Boolean(), nullable=False),
        sa.Column('analysis_status', sa.JSON(), nullable=False),
        sa.Column('spatial', sa.JSON(), nullable=False),
        sa.Column('snapshot', sa.JSON(), nullable=False),
        sa.Column('inventory_snapshot', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('analyzed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['refrigerator_id'], ['refrigerators.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('storage_key'),
    )
    op.create_index(op.f('ix_fridge_scans_created_at'), 'fridge_scans', ['created_at'], unique=False)
    op.create_index(op.f('ix_fridge_scans_household_id'), 'fridge_scans', ['household_id'], unique=False)
    op.create_index(op.f('ix_fridge_scans_refrigerator_id'), 'fridge_scans', ['refrigerator_id'], unique=False)
    op.create_table(
        'household_members',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('household_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('role', sa.String(length=20), nullable=False),
        sa.Column('joined_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('household_id', 'user_id'),
    )
    op.create_index(op.f('ix_household_members_household_id'), 'household_members', ['household_id'], unique=False)
    op.create_index(op.f('ix_household_members_user_id'), 'household_members', ['user_id'], unique=False)
    op.create_table(
        'inventory_transactions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('household_id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('category', sa.String(length=40), nullable=False),
        sa.Column('unit', sa.String(length=24), nullable=False),
        sa.Column('kind', sa.String(length=24), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=False),
        sa.Column('reason', sa.String(length=240), nullable=False),
        sa.Column('price', sa.Float(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('quantity > 0', name='positive_transaction_quantity'),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['product_id'], ['inventory_products.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_inventory_transactions_household_id'), 'inventory_transactions', ['household_id'], unique=False)
    op.create_index(op.f('ix_inventory_transactions_kind'), 'inventory_transactions', ['kind'], unique=False)
    op.create_index(op.f('ix_inventory_transactions_product_id'), 'inventory_transactions', ['product_id'], unique=False)
    op.create_index('ix_transaction_household_created', 'inventory_transactions', ['household_id', 'created_at'], unique=False)
    op.create_table(
        'restock_recommendations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('household_id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=True),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('name_key', sa.String(length=120), nullable=False),
        sa.Column('unit', sa.String(length=24), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=True),
        sa.Column('dismissed', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('quantity IS NULL OR quantity > 0', name='positive_restock_quantity'),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['product_id'], ['inventory_products.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('household_id', 'name_key', 'unit'),
    )
    op.create_index(op.f('ix_restock_recommendations_household_id'), 'restock_recommendations', ['household_id'], unique=False)
    op.create_table(
        'session_tokens',
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('token_hash'),
    )
    op.create_index(op.f('ix_session_tokens_expires_at'), 'session_tokens', ['expires_at'], unique=False)
    op.create_index(op.f('ix_session_tokens_user_id'), 'session_tokens', ['user_id'], unique=False)
    op.create_table(
        'shelf_locations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('refrigerator_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=80), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['refrigerator_id'], ['refrigerators.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('refrigerator_id', 'name'),
    )
    op.create_index(op.f('ix_shelf_locations_refrigerator_id'), 'shelf_locations', ['refrigerator_id'], unique=False)
    op.create_table(
        'vendors',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('owner_id', sa.Integer(), nullable=True),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('delivery_fee', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('eta_min', sa.Integer(), nullable=False),
        sa.Column('eta_max', sa.Integer(), nullable=False),
        sa.Column('distance_km', sa.Float(), nullable=True),
        sa.Column('demo', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('owner_id'),
    )
    op.create_index(op.f('ix_vendors_demo'), 'vendors', ['demo'], unique=False)
    op.create_table(
        'consumption_records',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('household_id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('transaction_id', sa.Integer(), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['product_id'], ['inventory_products.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['transaction_id'], ['inventory_transactions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('transaction_id'),
    )
    op.create_index(op.f('ix_consumption_records_household_id'), 'consumption_records', ['household_id'], unique=False)
    op.create_index(op.f('ix_consumption_records_product_id'), 'consumption_records', ['product_id'], unique=False)
    op.create_table(
        'detection_results',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('scan_id', sa.Integer(), nullable=False),
        sa.Column('inventory_id', sa.Integer(), nullable=True),
        sa.Column('label', sa.String(length=120), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=True),
        sa.Column('category', sa.String(length=40), nullable=False),
        sa.Column('location', sa.String(length=80), nullable=False),
        sa.Column('bbox', sa.JSON(), nullable=False),
        sa.Column('source', sa.String(length=50), nullable=False),
        sa.Column('dismissed', sa.Boolean(), nullable=False),
        sa.CheckConstraint('confidence IS NULL OR (confidence >= 0 AND confidence <= 1)'),
        sa.ForeignKeyConstraint(['inventory_id'], ['inventory_products.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['scan_id'], ['fridge_scans.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_detection_results_inventory_id'), 'detection_results', ['inventory_id'], unique=False)
    op.create_index(op.f('ix_detection_results_scan_id'), 'detection_results', ['scan_id'], unique=False)
    op.create_table(
        'generated_images',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('household_id', sa.Integer(), nullable=False),
        sa.Column('scan_id', sa.Integer(), nullable=True),
        sa.Column('recipe_id', sa.Integer(), nullable=True),
        sa.Column('kind', sa.String(length=30), nullable=False),
        sa.Column('prompt', sa.Text(), nullable=False),
        sa.Column('path', sa.String(length=80), nullable=False),
        sa.Column('provider', sa.String(length=70), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['recipe_id'], ['recipes.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['scan_id'], ['fridge_scans.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('path'),
    )
    op.create_index(op.f('ix_generated_images_created_at'), 'generated_images', ['created_at'], unique=False)
    op.create_index(op.f('ix_generated_images_household_id'), 'generated_images', ['household_id'], unique=False)
    op.create_index(op.f('ix_generated_images_scan_id'), 'generated_images', ['scan_id'], unique=False)
    op.create_table(
        'notifications',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('freshness_alert_id', sa.Integer(), nullable=True),
        sa.Column('restock_recommendation_id', sa.Integer(), nullable=True),
        sa.Column('title', sa.String(length=160), nullable=False),
        sa.Column('message', sa.String(length=240), nullable=False),
        sa.Column('kind', sa.String(length=40), nullable=False),
        sa.Column('read', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['freshness_alert_id'], ['freshness_alerts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['restock_recommendation_id'], ['restock_recommendations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'freshness_alert_id'),
        sa.UniqueConstraint('user_id', 'restock_recommendation_id'),
    )
    op.create_index(op.f('ix_notifications_freshness_alert_id'), 'notifications', ['freshness_alert_id'], unique=False)
    op.create_index(op.f('ix_notifications_user_id'), 'notifications', ['user_id'], unique=False)
    op.create_index(op.f('ix_notifications_restock_recommendation_id'), 'notifications', ['restock_recommendation_id'], unique=False)
    op.create_table(
        'order_vendors',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('order_id', sa.Integer(), nullable=False),
        sa.Column('vendor_id', sa.Integer(), nullable=True),
        sa.Column('vendor_name', sa.String(length=120), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('delivery', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['order_id'], ['orders.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['vendor_id'], ['vendors.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('order_id', 'vendor_id'),
    )
    op.create_index(op.f('ix_order_vendors_order_id'), 'order_vendors', ['order_id'], unique=False)
    op.create_index(op.f('ix_order_vendors_status'), 'order_vendors', ['status'], unique=False)
    op.create_index(op.f('ix_order_vendors_vendor_id'), 'order_vendors', ['vendor_id'], unique=False)
    op.create_table(
        'vendor_listings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('vendor_id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('price', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('stock', sa.Integer(), nullable=False),
        sa.Column('available', sa.Boolean(), nullable=False),
        sa.Column('offer', sa.String(length=120), nullable=False),
        sa.Column('offer_price', sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('offer_price IS NULL OR (offer_price > 0 AND offer_price <= price)'),
        sa.CheckConstraint('price > 0 AND stock >= 0'),
        sa.ForeignKeyConstraint(['product_id'], ['grocery_products.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['vendor_id'], ['vendors.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('vendor_id', 'product_id'),
    )
    op.create_index(op.f('ix_vendor_listings_product_id'), 'vendor_listings', ['product_id'], unique=False)
    op.create_index(op.f('ix_vendor_listings_vendor_id'), 'vendor_listings', ['vendor_id'], unique=False)
    op.create_table(
        'waste_records',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('household_id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('transaction_id', sa.Integer(), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=False),
        sa.Column('reason', sa.String(length=240), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['product_id'], ['inventory_products.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['transaction_id'], ['inventory_transactions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('transaction_id'),
    )
    op.create_index(op.f('ix_waste_records_household_id'), 'waste_records', ['household_id'], unique=False)
    op.create_index(op.f('ix_waste_records_product_id'), 'waste_records', ['product_id'], unique=False)
    op.create_table(
        'cart_items',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('cart_id', sa.Integer(), nullable=False),
        sa.Column('listing_id', sa.Integer(), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('quantity > 0'),
        sa.ForeignKeyConstraint(['cart_id'], ['shopping_carts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['listing_id'], ['vendor_listings.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('cart_id', 'listing_id'),
    )
    op.create_index(op.f('ix_cart_items_cart_id'), 'cart_items', ['cart_id'], unique=False)
    op.create_table(
        'order_items',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('order_vendor_id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=True),
        sa.Column('listing_id', sa.Integer(), nullable=True),
        sa.Column('product_name', sa.String(length=120), nullable=False),
        sa.Column('vendor_name', sa.String(length=120), nullable=False),
        sa.Column('unit', sa.String(length=55), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('price', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('savings', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.CheckConstraint('quantity > 0'),
        sa.ForeignKeyConstraint(['listing_id'], ['vendor_listings.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['order_vendor_id'], ['order_vendors.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['product_id'], ['grocery_products.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_order_items_order_vendor_id'), 'order_items', ['order_vendor_id'], unique=False)
    op.create_index(op.f('ix_order_items_product_id'), 'order_items', ['product_id'], unique=False)
    op.create_table(
        'reviews',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('vendor_id', sa.Integer(), nullable=False),
        sa.Column('reviewer_id', sa.Integer(), nullable=True),
        sa.Column('order_vendor_id', sa.Integer(), nullable=True),
        sa.Column('rating', sa.Integer(), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('reviewer_name', sa.String(length=100), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('rating BETWEEN 1 AND 5'),
        sa.ForeignKeyConstraint(['order_vendor_id'], ['order_vendors.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['reviewer_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['vendor_id'], ['vendors.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('order_vendor_id', 'reviewer_id'),
    )
    op.create_index(op.f('ix_reviews_vendor_id'), 'reviews', ['vendor_id'], unique=False)
    op.create_table(
        'segmentation_results',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('detection_id', sa.Integer(), nullable=False),
        sa.Column('model', sa.String(length=80), nullable=False),
        sa.Column('path', sa.String(length=80), nullable=False),
        sa.Column('bbox', sa.JSON(), nullable=False),
        sa.Column('area_pixels', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['detection_id'], ['detection_results.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('detection_id'),
    )


def downgrade() -> None:
    op.drop_table('segmentation_results')
    op.drop_index(op.f('ix_reviews_vendor_id'), table_name='reviews')
    op.drop_table('reviews')
    op.drop_index(op.f('ix_order_items_product_id'), table_name='order_items')
    op.drop_index(op.f('ix_order_items_order_vendor_id'), table_name='order_items')
    op.drop_table('order_items')
    op.drop_index(op.f('ix_cart_items_cart_id'), table_name='cart_items')
    op.drop_table('cart_items')
    op.drop_index(op.f('ix_waste_records_product_id'), table_name='waste_records')
    op.drop_index(op.f('ix_waste_records_household_id'), table_name='waste_records')
    op.drop_table('waste_records')
    op.drop_index(op.f('ix_vendor_listings_vendor_id'), table_name='vendor_listings')
    op.drop_index(op.f('ix_vendor_listings_product_id'), table_name='vendor_listings')
    op.drop_table('vendor_listings')
    op.drop_index(op.f('ix_order_vendors_vendor_id'), table_name='order_vendors')
    op.drop_index(op.f('ix_order_vendors_status'), table_name='order_vendors')
    op.drop_index(op.f('ix_order_vendors_order_id'), table_name='order_vendors')
    op.drop_table('order_vendors')
    op.drop_index(op.f('ix_notifications_restock_recommendation_id'), table_name='notifications')
    op.drop_index(op.f('ix_notifications_user_id'), table_name='notifications')
    op.drop_index(op.f('ix_notifications_freshness_alert_id'), table_name='notifications')
    op.drop_table('notifications')
    op.drop_index(op.f('ix_generated_images_scan_id'), table_name='generated_images')
    op.drop_index(op.f('ix_generated_images_household_id'), table_name='generated_images')
    op.drop_index(op.f('ix_generated_images_created_at'), table_name='generated_images')
    op.drop_table('generated_images')
    op.drop_index(op.f('ix_detection_results_scan_id'), table_name='detection_results')
    op.drop_index(op.f('ix_detection_results_inventory_id'), table_name='detection_results')
    op.drop_table('detection_results')
    op.drop_index(op.f('ix_consumption_records_product_id'), table_name='consumption_records')
    op.drop_index(op.f('ix_consumption_records_household_id'), table_name='consumption_records')
    op.drop_table('consumption_records')
    op.drop_index(op.f('ix_vendors_demo'), table_name='vendors')
    op.drop_table('vendors')
    op.drop_index(op.f('ix_shelf_locations_refrigerator_id'), table_name='shelf_locations')
    op.drop_table('shelf_locations')
    op.drop_index(op.f('ix_session_tokens_user_id'), table_name='session_tokens')
    op.drop_index(op.f('ix_session_tokens_expires_at'), table_name='session_tokens')
    op.drop_table('session_tokens')
    op.drop_index(op.f('ix_restock_recommendations_household_id'), table_name='restock_recommendations')
    op.drop_table('restock_recommendations')
    op.drop_index('ix_transaction_household_created', table_name='inventory_transactions')
    op.drop_index(op.f('ix_inventory_transactions_product_id'), table_name='inventory_transactions')
    op.drop_index(op.f('ix_inventory_transactions_kind'), table_name='inventory_transactions')
    op.drop_index(op.f('ix_inventory_transactions_household_id'), table_name='inventory_transactions')
    op.drop_table('inventory_transactions')
    op.drop_index(op.f('ix_household_members_user_id'), table_name='household_members')
    op.drop_index(op.f('ix_household_members_household_id'), table_name='household_members')
    op.drop_table('household_members')
    op.drop_index(op.f('ix_fridge_scans_refrigerator_id'), table_name='fridge_scans')
    op.drop_index(op.f('ix_fridge_scans_household_id'), table_name='fridge_scans')
    op.drop_index(op.f('ix_fridge_scans_created_at'), table_name='fridge_scans')
    op.drop_table('fridge_scans')
    op.drop_index(op.f('ix_freshness_alerts_product_id'), table_name='freshness_alerts')
    op.drop_table('freshness_alerts')
    op.drop_index(op.f('ix_expiry_records_product_id'), table_name='expiry_records')
    op.drop_table('expiry_records')
    op.drop_index(op.f('ix_users_household_id'), table_name='users')
    op.drop_index(op.f('ix_users_email'), table_name='users')
    op.drop_table('users')
    op.drop_table('shopping_carts')
    op.drop_index(op.f('ix_refrigerators_household_id'), table_name='refrigerators')
    op.drop_table('refrigerators')
    op.drop_index(op.f('ix_recipe_ingredients_recipe_id'), table_name='recipe_ingredients')
    op.drop_table('recipe_ingredients')
    op.drop_index(op.f('ix_orders_household_id'), table_name='orders')
    op.drop_index(op.f('ix_orders_created_at'), table_name='orders')
    op.drop_table('orders')
    op.drop_index(op.f('ix_inventory_products_household_id'), table_name='inventory_products')
    op.drop_index('ix_inventory_household_name', table_name='inventory_products')
    op.drop_table('inventory_products')
    op.drop_index(op.f('ix_cooking_history_recipe_id'), table_name='cooking_history')
    op.drop_index(op.f('ix_cooking_history_household_id'), table_name='cooking_history')
    op.drop_table('cooking_history')
    op.drop_table('recipes')
    op.drop_table('product_categories')
    op.drop_table('households')
    op.drop_index(op.f('ix_grocery_products_name_key'), table_name='grocery_products')
    op.drop_index(op.f('ix_grocery_products_category'), table_name='grocery_products')
    op.drop_table('grocery_products')
