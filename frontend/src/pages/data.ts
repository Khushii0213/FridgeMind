export type InventoryItem = {
  id: number;
  name: string;
  category: string;
  quantity: number;
  unit: string;
  confidence?: number | null;
  location?: string | null;
  purchase_date?: string | null;
  expiry_date?: string | null;
  recorded_expiry_date?: string | null;
  opening_date?: string | null;
  date_source: string;
  expiry_kind: string;
  shelf_life_days?: number | null;
  storage?: string | null;
  notes?: string | null;
  status: string;
  days_left?: number | null;
};

export type Detection = {
  id: number;
  name: string;
  label: string;
  confidence: number | null;
  bbox: [number, number, number, number];
  category: string;
  location: string;
  inventory_id?: number | null;
  source?: string;
  observation_type?: 'food' | 'container';
  has_mask: boolean;
  mask?: { provider: string; area_pixels: number; url: string } | null;
};

export type Scan = {
  id: number;
  created_at: string;
  status: string;
  filename: string;
  image_url: string;
  detection_url?: string | null;
  segmentation_url?: string | null;
  detections: Detection[];
  snapshot?: unknown;
  analysis_status?: {
    detection?: string;
    container_detection?: string;
    segmentation?: string;
    detection_available?: boolean;
    container_detection_available?: boolean;
    container_detection_count?: number;
  } | null;
  analyzed_at?: string | null;
  confirmed_at?: string | null;
};

export type Model = { available: boolean; provider: string; detail: string };
export type VisionStatus = {
  detection: Model;
  container_detection?: Model;
  segmentation: Model;
  ocr: Model;
  image_generation: Model;
};

export function detectionTitle(detection: Detection) {
  const name =
    detection.observation_type === 'container'
      ? detection.label || detection.name
      : detection.name || detection.label;
  return name.charAt(0).toUpperCase() + name.slice(1);
}

export const statuses = [
  { value: '', label: 'All freshness statuses' },
  { value: 'fresh', label: 'Fresh' },
  { value: 'use_soon', label: 'Use soon' },
  { value: 'expiring', label: 'Expiring' },
  { value: 'expired', label: 'Expired' },
  { value: 'unknown', label: 'Unknown' },
];

export const statusTones = {
  fresh: 'success',
  use_soon: 'warning',
  expiring: 'warning',
  expired: 'error',
  unknown: 'neutral',
} as const;

export const dateSources: Record<string, string> = {
  printed: 'OCR-confirmed printed date',
  user: 'User-entered date',
  estimated: 'Estimated shelf life',
  unknown: 'Unknown date',
};

export const categories = [
  'Fruits',
  'Vegetables',
  'Dairy',
  'Bakery',
  'Beverages',
  'Grains and pulses',
  'Packaged food',
  'Household essentials',
  'Protein',
  'Other',
];
