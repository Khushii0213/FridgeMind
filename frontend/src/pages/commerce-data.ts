export type Product = {
  id: number;
  name: string;
  category: string;
  description: string;
  unit: string;
  image_url?: string | null;
  price?: number | null;
  listing_count: number;
};
export type Listing = {
  id: number;
  product_id: number;
  product_name: string;
  category: string;
  unit: string;
  image_url?: string | null;
  vendor_id: number;
  vendor_name: string;
  rating: number;
  review_count: number;
  price: number;
  list_price: number;
  stock: number;
  available: boolean;
  offer?: string | null;
  delivery_fee: number;
  eta_min: number;
  eta_max: number;
  distance_km?: number | null;
  tags: string[];
};
export type CartItem = Listing & {
  cart_item_id: number;
  quantity: number;
  line_total: number;
  alternatives: Listing[];
};
export type CartGroup = {
  vendor_id: number;
  vendor_name: string;
  delivery_fee: number;
  subtotal: number;
  items: CartItem[];
};
export type Cart = {
  groups: CartGroup[];
  subtotal: number;
  delivery: number;
  total: number;
  savings: number;
  item_count: number;
  delivery_options?: { id: string; fee: number }[];
};
export type OrderItem = {
  id?: number;
  product_name: string;
  vendor_name: string;
  quantity: number;
  price: number;
  unit: string;
};
export type OrderVendor = {
  id: number;
  vendor_id: number;
  vendor_name: string;
  status: string;
  reviewed?: boolean;
};
export type Order = {
  id: number;
  status: string;
  created_at: string;
  total: number;
  subtotal: number;
  delivery: number;
  savings: number;
  address: string;
  delivery_option: string;
  items: OrderItem[];
  vendors?: OrderVendor[];
};

export const vendorStatuses = ['confirmed', 'preparing', 'out_for_delivery', 'delivered', 'cancelled'];
