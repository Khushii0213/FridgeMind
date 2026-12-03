import { useAuth } from '../lib/auth';
import { useEffect, useRef, useState, type FormEvent, type PointerEvent } from 'react';
import {
  Camera,
  Check,
  ChevronRight,
  Clock3,
  Image,
  Layers3,
  LoaderCircle,
  Package,
  PackagePlus,
  Pencil,
  Plus,
  ScanLine,
  Search,
  SquareDashed,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, apiBlob, useData, useInvalidate } from '../lib/api';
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
  displayQuantity,
  errorText,
  quantity,
  titleCase,
  useAction,
} from './feature-kit';
import {
  categories,
  dateSources,
  detectionTitle,
  statuses,
  statusTones,
  type Detection,
  type InventoryItem,
  type Scan,
  type VisionStatus,
} from './data';

export function formatConfidence(value: number | null | undefined, source?: string) {
  return value == null
    ? source === 'manual'
      ? 'Manual observation'
      : 'Curated example'
    : `${Math.round((value <= 1 ? 100 : 1) * value)}%`;
}

export function Status({ value }: { value: string }) {
  return (
    <Tag tone={statusTones[value as keyof typeof statusTones] ?? 'neutral'}>
      {statuses.find((status) => status.value === value)?.label ?? titleCase(value)}
    </Tag>
  );
}

type DraftItem = Omit<InventoryItem, 'id' | 'status' | 'days_left' | 'recorded_expiry_date'>;
const blankItem: DraftItem = {
  name: '',
  category: 'Other',
  unit: 'pcs',
  quantity: 1,
  location: 'Main shelf',
  purchase_date: '',
  expiry_date: '',
  opening_date: '',
  date_source: 'unknown',
  expiry_kind: 'expiry',
  shelf_life_days: null,
  storage: 'refrigerated',
  notes: '',
};

export function InventoryEditor({
  item,
  onClose,
  printed,
}: {
  item?: InventoryItem;
  onClose: () => void;
  printed?: { date: string; kind: string };
}) {
  const [draft, setDraft] = useState<DraftItem>({
    ...blankItem,
    ...item,
    expiry_date: item
      ? (item.recorded_expiry_date ?? (item.date_source === 'estimated' ? '' : item.expiry_date))
      : '',
    ...(printed
      ? {
          expiry_date: printed.date,
          date_source: 'printed',
          expiry_kind: printed.kind === 'best_before' ? 'best_before' : 'expiry',
        }
      : {}),
  });
  const action = useAction();
  function change<K extends keyof DraftItem>(key: K, value: DraftItem[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const body = {
      ...draft,
      purchase_date: draft.purchase_date || null,
      expiry_date: draft.expiry_date || null,
      opening_date: draft.opening_date || null,
      shelf_life_days: draft.shelf_life_days || null,
      date_source:
        draft.expiry_date && draft.date_source === 'unknown'
          ? 'user'
          : draft.expiry_date
            ? draft.date_source
            : draft.shelf_life_days
              ? 'estimated'
              : 'unknown',
    };
    const result = await action.run(() =>
      api<InventoryItem>(item ? `/inventory/${item.id}` : '/inventory', {
        method: item ? 'PATCH' : 'POST',
        body,
      }),
    );
    if (result) onClose();
  }

  const categoryOptions = Array.from(new Set([...categories, draft.category])).map((value) => ({
    value,
    label: value,
  }));
  return (
    <Modal
      title={item ? 'Edit product' : 'Add a product'}
      description={
        printed
          ? 'Review the printed date against the packaging before saving.'
          : 'Record a quantity, location, and any dates you know.'
      }
      onClose={onClose}
    >
      <form onSubmit={submit} className="feature-form">
        <div className="feature-form-grid">
          <Field label="Product name">
            <input
              required
              maxLength={120}
              value={draft.name}
              onChange={(event) => change('name', event.target.value)}
            />
          </Field>
          <Select
            label="Category"
            value={draft.category}
            options={categoryOptions}
            onChange={(value) => change('category', value)}
          />
          <Field label="Quantity">
            <input
              required
              type="number"
              min="0"
              step="any"
              value={draft.quantity}
              onChange={(event) => change('quantity', Number(event.target.value))}
            />
          </Field>
          <Field label="Unit">
            <input
              required
              maxLength={30}
              value={draft.unit}
              onChange={(event) => change('unit', event.target.value)}
              placeholder="pcs, g, ml"
            />
          </Field>
          <Field label="Storage location">
            <input
              value={draft.location ?? ''}
              onChange={(event) => change('location', event.target.value)}
              placeholder="Main shelf"
            />
          </Field>
          <Select
            label="Storage conditions"
            value={draft.storage ?? 'refrigerated'}
            onChange={(value) => change('storage', value)}
            options={['refrigerated', 'frozen', 'pantry', 'room temperature'].map((value) => ({
              value,
              label: titleCase(value),
            }))}
          />
          <Field label="Purchase date">
            <input
              type="date"
              value={draft.purchase_date ?? ''}
              onChange={(event) => change('purchase_date', event.target.value)}
            />
          </Field>
          <Field label="Opening date">
            <input
              type="date"
              value={draft.opening_date ?? ''}
              onChange={(event) => change('opening_date', event.target.value)}
            />
          </Field>
          <Field label="Printed or known date">
            <input
              type="date"
              value={draft.expiry_date ?? ''}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  expiry_date: event.target.value,
                  date_source: 'user',
                }))
              }
            />
          </Field>
          <Select
            label="Date type"
            value={draft.expiry_kind}
            onChange={(value) => change('expiry_kind', value)}
            options={[
              { value: 'expiry', label: 'Expiry' },
              { value: 'best_before', label: 'Best before' },
            ]}
          />
          <Field label="Estimated shelf life (days)">
            <input
              type="number"
              min="1"
              max="3650"
              step="1"
              value={draft.shelf_life_days ?? ''}
              onChange={(event) =>
                change('shelf_life_days', event.target.value ? Number(event.target.value) : null)
              }
            />
          </Field>
          <Field label="Date source">
            <input
              readOnly
              value={
                dateSources[
                  draft.expiry_date ? draft.date_source : draft.shelf_life_days ? 'estimated' : 'unknown'
                ] ?? dateSources.unknown
              }
            />
          </Field>
        </div>
        <Field label="Notes">
          <textarea
            rows={2}
            value={draft.notes ?? ''}
            onChange={(event) => change('notes', event.target.value)}
          />
        </Field>
        <ActionFeedback action={action} />
        <div className="feature-modal-actions">
          <Action secondary onClick={onClose}>
            Cancel
          </Action>
          <Action type="submit" disabled={action.pending}>
            <Check size={16} /> {printed ? 'Confirm date and save' : 'Save product'}
          </Action>
        </div>
      </form>
    </Modal>
  );
}

export function RecordInventoryAction({
  item,
  mode,
  onClose,
}: {
  item: InventoryItem;
  mode: 'consume' | 'waste' | 'delete';
  onClose: () => void;
}) {
  const [amount, setAmount] = useState(item.quantity);
  const [reason, setReason] = useState('');
  const action = useAction();
  const title = { consume: 'Record consumption', waste: 'Record food waste', delete: 'Remove product' }[mode];
  async function submit(event: FormEvent) {
    event.preventDefault();
    const result = await action.run(() =>
      mode === 'delete'
        ? api<unknown>(`/inventory/${item.id}`, { method: 'DELETE' }).then(() => true)
        : api(`/inventory/${item.id}/${mode}`, {
            method: 'POST',
            body: { quantity: amount, reason: reason || undefined },
          }),
    );
    if (result) onClose();
  }

  return (
    <Modal
      title={title}
      description={
        mode === 'delete'
          ? `Remove ${item.name} from the current fridge inventory?`
          : `${quantity(item.quantity)} ${item.unit} of ${item.name} currently in stock.`
      }
      onClose={onClose}
    >
      <form onSubmit={submit} className="feature-form">
        {mode !== 'delete' && (
          <>
            <Field label={`Quantity (${item.unit})`}>
              <input
                type="number"
                required
                min="0.01"
                max={item.quantity}
                step="any"
                value={amount}
                onChange={(event) => setAmount(Number(event.target.value))}
              />
            </Field>
            {mode === 'waste' && (
              <Field label="Reason">
                <input
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                  placeholder="For example, spoiled"
                />
              </Field>
            )}
          </>
        )}
        <ActionFeedback action={action} />
        <div className="feature-modal-actions">
          <Action secondary onClick={onClose}>
            Cancel
          </Action>
          <Action type="submit" danger={mode === 'delete'} disabled={action.pending}>
            {title}
          </Action>
        </div>
      </form>
    </Modal>
  );
}

export function ScanImage({
  scan,
  view = 'original',
  className,
}: {
  scan: Scan;
  view?: 'original' | 'detection' | 'segmentation';
  className?: string;
}) {
  const url =
    view === 'detection'
      ? scan.detection_url
      : view === 'segmentation'
        ? scan.segmentation_url
        : scan.image_url;
  if (!url)
    return (
      <Blank
        title="Image view unavailable"
        description="Run a scan with the corresponding model to create this view."
        icon={<Image size={24} />}
      />
    );
  return (
    <PrivateImage
      src={url}
      alt={`${view === 'original' ? 'Original' : titleCase(view)} refrigerator scan`}
      className={className}
    />
  );
}

export function PrivateImage({ src, alt, className = '' }: { src: string; alt: string; className?: string }) {
  const [url, setUrl] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    let objectUrl = '';
    setUrl('');
    setError('');
    apiBlob(src)
      .then((blob) => {
        if (active) {
          objectUrl = URL.createObjectURL(blob);
          setUrl(objectUrl);
        }
      })
      .catch((problem) => {
        if (active) setError(problem instanceof Error ? problem.message : 'Image unavailable.');
      });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [src]);
  return error ? (
    <Feedback>{error}</Feedback>
  ) : url ? (
    <img className={`feature-scan-image ${className}`} src={url} alt={alt} />
  ) : (
    <div className="feature-loading" role="status">
      Loading image…
    </div>
  );
}

type ReviewItem = {
  name: string;
  category: string;
  quantity: number;
  unit: string;
  location: string;
  confidence?: number;
  detection_id?: number;
  inventory_id?: number;
  bbox?: Detection['bbox'];
  create_new?: boolean;
  replace_quantity?: boolean;
  containerLabel?: string;
};

function draftDetections(detections: Detection[]): ReviewItem[] {
  return detections.map((detection) => {
    const containerLabel = detection.observation_type === 'container' ? detectionTitle(detection) : undefined;
    return {
      name: containerLabel ? '' : detection.name || detection.label,
      category: containerLabel ? 'Other' : detection.category || 'Other',
      quantity: 1,
      unit: 'pcs',
      location: detection.location || 'Main shelf',
      confidence: containerLabel ? undefined : (detection.confidence ?? undefined),
      detection_id: detection.id,
      inventory_id: containerLabel ? undefined : (detection.inventory_id ?? undefined),
      bbox: detection.bbox?.length === 4 ? detection.bbox : undefined,
      containerLabel,
    };
  });
}

function analyzePhoto(id: number) {
  return api<Scan>(`/scans/${id}/analyze`, { method: 'POST' });
}

type AutomaticAnalysis =
  | { scanId: number; status: 'pending' }
  | { scanId: number; status: 'failed'; error: string };

function ReviewScan({
  scan,
  inventory,
  onUpdate,
  automaticPending,
  automaticError,
}: {
  scan: Scan;
  inventory: InventoryItem[];
  onUpdate: (scan: Scan) => void;
  automaticPending: boolean;
  automaticError?: string;
}) {
  const [items, setItems] = useState<ReviewItem[]>(() => draftDetections(scan.detections));
  const [view, setView] = useState<'original' | 'detection' | 'segmentation'>(() =>
    scan.detection_url && scan.detections.some((item) => item.bbox?.length === 4) ? 'detection' : 'original',
  );
  const [selection, setSelection] = useState<{ name?: string; id?: number }>();
  const [selectedMask, setSelectedMask] = useState<Detection>();
  const [dismissedContainers, setDismissedContainers] = useState<number[]>([]);
  const action = useAction();
  const confirmed = Boolean(scan.confirmed_at || scan.status === 'confirmed');
  const analyzed = Boolean(scan.analyzed_at || scan.status === 'analyzed');
  const hasMasks = scan.detections.some((detection) => detection.has_mask);
  const hasBoxes = scan.detections.some((detection) => detection.bbox?.length === 4);
  const retryAvailable = Boolean(
    (!analyzed && automaticError) ||
      (analyzed &&
        scan.analysis_status?.detection_available === false &&
        scan.analysis_status.container_detection_available !== true),
  );
  const noProductsDetected = analyzed && scan.analysis_status?.detection_available !== false;
  const analysisNotes = [
    scan.analysis_status?.detection,
    scan.analysis_status?.container_detection,
    scan.analysis_status?.segmentation,
  ].filter((value): value is string => typeof value === 'string' && Boolean(value));
  const visibleDetections = scan.detections.filter((item) => !dismissedContainers.includes(item.id));
  const containerCount = visibleDetections.filter((item) => item.observation_type === 'container').length;
  const productCount = visibleDetections.length - containerCount;
  const reviewCount = items.filter((item) => !item.containerLabel || item.name.trim()).length;

  function updateItem(index: number, update: Partial<ReviewItem>) {
    setItems((current) =>
      current.map((item, itemIndex) => (itemIndex === index ? { ...item, ...update } : item)),
    );
  }

  async function analyze() {
    const result = await action.run(() => analyzePhoto(scan.id));
    if (result) {
      onUpdate(result);
      setItems(draftDetections(result.detections || []));
      setDismissedContainers([]);
      setView(
        result.detections.some((detection) => detection.bbox?.length === 4) && result.detection_url
          ? 'detection'
          : 'original',
      );
    }
  }

  async function confirm(event: FormEvent) {
    event.preventDefault();
    const products = items.flatMap(({ containerLabel, ...item }) => {
      const name = item.name.trim();
      return containerLabel && !name ? [] : [{ ...item, name }];
    });
    const result = await action.run(
      () =>
        api<Scan>(`/scans/${scan.id}/confirm`, {
          method: 'POST',
          body: {
            items: products,
            ...(dismissedContainers.length ? { dismissed_container_ids: dismissedContainers } : {}),
          },
        }),
      'Inventory and scan snapshot saved.',
    );
    if (result) onUpdate(result);
  }

  function removeItem(index: number) {
    const item = items[index];
    if (item.containerLabel && item.detection_id) {
      const detectionId = item.detection_id;
      setDismissedContainers((current) => [...current, detectionId]);
    }
    setItems((current) => current.filter((_, itemIndex) => itemIndex !== index));
  }

  function onSegmentation(updated: Scan) {
    onUpdate(updated);
    const observations = draftDetections(updated.detections);
    setItems((previous) => [
      ...previous.map((item) => {
        const observation = observations.find((candidate) => candidate.detection_id === item.detection_id);
        return observation ? { ...item, bbox: observation.bbox } : item;
      }),
      ...observations.filter(
        (item) => !scan.detections.some((detection) => detection.id === item.detection_id),
      ),
    ]);
    setView('segmentation');
    setSelection(undefined);
  }

  return (
    <Panel className="scan-review">
      <PanelHeading
        title="Scan review"
        description={
          automaticPending
            ? calendarDate(scan.created_at)
            : `${calendarDate(scan.created_at)} · ${productCount} ${productCount === 1 ? 'product' : 'products'} · ${containerCount} ${containerCount === 1 ? 'container' : 'containers'}`
        }
        action={
          !confirmed &&
          !automaticPending && (
            <Action secondary={analyzed && !retryAvailable} onClick={analyze} disabled={action.pending}>
              <ScanLine size={17} />{' '}
              {action.pending
                ? 'Working…'
                : retryAvailable
                  ? 'Retry analysis'
                  : analyzed
                    ? 'Analyze again'
                    : 'Analyze image'}
            </Action>
          )
        }
      />
      {automaticPending && (
        <div className="feature-loading" role="status">
          <LoaderCircle size={20} /> Photo saved. Looking for products and containers…
        </div>
      )}
      <div className="scan-view-tabs" aria-label="Image views">
        {(['original', 'detection', 'segmentation'] as const).map((key) => (
          <Action
            key={key}
            secondary={view !== key}
            disabled={
              key === 'detection'
                ? !scan.detection_url || !hasBoxes
                : key === 'segmentation'
                  ? !scan.segmentation_url || !hasMasks
                  : false
            }
            onClick={() => setView(key)}
          >
            {key === 'original' ? (
              <Image size={16} />
            ) : key === 'detection' ? (
              <ScanLine size={16} />
            ) : (
              <Layers3 size={16} />
            )}
            {titleCase(key)}
          </Action>
        ))}
      </div>
      <ScanImage
        key={`${view}-${scan.analyzed_at ?? ''}-${scan.confirmed_at ?? ''}`}
        scan={scan}
        view={view}
      />
      <ActionFeedback action={action} />
      {automaticError && !analyzed && !action.pending && !action.error && (
        <Feedback>Photo saved. Automatic analysis could not finish. {automaticError}</Feedback>
      )}
      {analysisNotes.map((note) => (
        <Feedback tone="info" key={note}>
          {note}
        </Feedback>
      ))}
      <div className="feature-detection-tags">
        {visibleDetections.map((detection) =>
          detection.mask ? (
            <Action key={detection.id} secondary onClick={() => setSelectedMask(detection)}>
              <Layers3 size={14} /> {detection.observation_type === 'container' ? 'Container · ' : ''}
              {detectionTitle(detection)} · {formatConfidence(detection.confidence, detection.source)} · View
              mask
            </Action>
          ) : (
            <Tag key={detection.id} tone={detection.observation_type === 'container' ? 'neutral' : 'info'}>
              {detection.observation_type === 'container' ? 'Container · ' : ''}
              {detectionTitle(detection)} · {formatConfidence(detection.confidence, detection.source)}
            </Tag>
          ),
        )}
      </div>
      {confirmed ? (
        <Feedback tone="success">This scan has a saved inventory snapshot.</Feedback>
      ) : (
        !automaticPending && (
          <form className="feature-form" onSubmit={confirm}>
            <PanelHeading
              title="Products to confirm"
              description="Correct names and quantities. Link an existing product when it represents the same stock."
              action={
                <Action
                  secondary
                  onClick={() =>
                    setItems((current) => [
                      ...current,
                      { name: '', category: 'Other', quantity: 1, unit: 'pcs', location: 'Main shelf' },
                    ])
                  }
                >
                  <Plus size={16} /> Add missing product
                </Action>
              }
            />
            {!items.length && (
              <Blank
                title={
                  noProductsDetected ? 'No products identified automatically' : 'No products to review yet'
                }
                description={
                  noProductsDetected
                    ? 'The detector can miss hidden items or groceries it was never trained on. Try a closer photo or add missing products by name.'
                    : 'You can add products by name or try analyzing the saved photo.'
                }
                icon={<PackagePlus size={25} />}
              />
            )}
            {containerCount > 0 && (
              <Feedback tone="info">
                Enter the contents you know. Leave an entry blank to keep the container in the scan only.
              </Feedback>
            )}
            {items.map((item, index) => (
              <div
                className={`scan-draft${item.containerLabel ? ' scan-draft-container' : ''}`}
                key={item.detection_id ?? `manual-${index}`}
              >
                <div className="feature-form-grid">
                  {item.containerLabel && (
                    <div className="scan-container-title">
                      <Package size={17} /> <strong>{item.containerLabel}</strong>
                      <Tag tone="neutral">Container</Tag>
                    </div>
                  )}
                  <Field
                    label={item.containerLabel ? `Contents of ${item.containerLabel} (optional)` : 'Product'}
                    className={
                      item.containerLabel && !item.name.trim() ? 'scan-container-contents' : undefined
                    }
                  >
                    <input
                      required={!item.containerLabel}
                      value={item.name}
                      placeholder={item.containerLabel ? 'e.g. leftover dal' : undefined}
                      onChange={(event) =>
                        updateItem(index, {
                          name: event.target.value,
                          inventory_id: undefined,
                          replace_quantity: false,
                        })
                      }
                    />
                  </Field>
                  {(!item.containerLabel || item.name.trim()) && (
                    <>
                      <Field label="Category">
                        <input
                          required
                          value={item.category}
                          list="fridge-categories"
                          onChange={(event) => updateItem(index, { category: event.target.value })}
                        />
                      </Field>
                      <div className="scan-draft-quantity">
                        <Field label="Quantity">
                          <input
                            required
                            type="number"
                            min="0.01"
                            step="any"
                            value={item.quantity}
                            onChange={(event) => updateItem(index, { quantity: Number(event.target.value) })}
                          />
                        </Field>
                        <Field label="Unit">
                          <input
                            required
                            value={item.unit}
                            onChange={(event) => updateItem(index, { unit: event.target.value })}
                          />
                        </Field>
                      </div>
                      <Field label="Location">
                        <input
                          required
                          value={item.location}
                          onChange={(event) => updateItem(index, { location: event.target.value })}
                        />
                      </Field>
                      <Select
                        label="Inventory match"
                        value={item.inventory_id ? String(item.inventory_id) : item.create_new ? 'new' : ''}
                        onChange={(value) =>
                          updateItem(index, {
                            inventory_id: value && value !== 'new' ? Number(value) : undefined,
                            create_new: value === 'new',
                            replace_quantity: false,
                          })
                        }
                        options={[
                          { value: '', label: 'Find matching stock or add' },
                          { value: 'new', label: 'Create separate inventory stock' },
                          ...inventory.map((product) => ({
                            value: String(product.id),
                            label: `${product.name} · ${product.location || 'Unassigned'}`,
                          })),
                        ]}
                      />
                      {item.inventory_id && (
                        <label className="feature-checkbox">
                          <input
                            type="checkbox"
                            checked={Boolean(item.replace_quantity)}
                            onChange={(event) =>
                              updateItem(index, { replace_quantity: event.target.checked })
                            }
                          />{' '}
                          Update stored quantity
                        </label>
                      )}
                      {item.detection_id && (
                        <div>
                          <Action
                            secondary
                            onClick={() => setSelection({ id: item.detection_id, name: item.name })}
                          >
                            <SquareDashed size={16} /> Refine mask region
                          </Action>
                        </div>
                      )}
                    </>
                  )}
                </div>
                <Action
                  secondary
                  iconOnly
                  label={
                    item.containerLabel
                      ? `Dismiss ${item.containerLabel} suggestion`
                      : `Remove ${item.name || 'draft product'}`
                  }
                  onClick={() => removeItem(index)}
                >
                  <X size={16} />
                </Action>
              </div>
            ))}
            <datalist id="fridge-categories">
              {categories.map((category) => (
                <option key={category} value={category} />
              ))}
            </datalist>
            <details className="feature-details">
              <summary>Optional mask tools</summary>
              <p>Draw a mask around an item if you want to mark its location in the photo.</p>
              <Action secondary onClick={() => setSelection({})}>
                <SquareDashed size={17} /> Segment a selected region
              </Action>
            </details>
            <div className="feature-modal-actions">
              <Action type="submit" disabled={action.pending}>
                <Check size={17} />{' '}
                {reviewCount ? 'Confirm inventory' : containerCount ? 'Save scan' : 'Save empty observation'}
              </Action>
            </div>
          </form>
        )
      )}
      {selection && (
        <SegmentSelection
          scan={scan}
          selection={selection}
          onSaved={onSegmentation}
          onClose={() => setSelection(undefined)}
        />
      )}
      {selectedMask?.mask && (
        <Modal
          title={`${detectionTitle(selectedMask)} segmentation mask`}
          description={`${selectedMask.mask.provider} · ${quantity(selectedMask.mask.area_pixels)} mask pixels`}
          onClose={() => setSelectedMask(undefined)}
        >
          <PrivateImage src={selectedMask.mask.url} alt={`Pixel mask for ${detectionTitle(selectedMask)}`} />
        </Modal>
      )}
    </Panel>
  );
}

type Point = { x: number; y: number };

function SegmentSelection({
  scan,
  selection,
  onSaved,
  onClose,
}: {
  scan: Scan;
  selection: { id?: number; name?: string };
  onSaved: (scan: Scan) => void;
  onClose: () => void;
}) {
  const [name, setName] = useState(selection.name ?? '');
  const dragStart = useRef<Point | null>(null);
  const [bbox, setBounds] = useState<Detection['bbox']>();
  const action = useAction();

  function point(event: PointerEvent<HTMLDivElement>): Point {
    const rect = event.currentTarget.getBoundingClientRect();
    const clamp = (value: number) => Math.max(0, Math.min(1, value));
    return {
      x: clamp((event.clientX - rect.left) / rect.width),
      y: clamp((event.clientY - rect.top) / rect.height),
    };
  }

  function draw(event: PointerEvent<HTMLDivElement>) {
    if (!dragStart.current) return;
    const start = dragStart.current;
    const end = point(event);
    setBounds([
      Math.min(start.x, end.x),
      Math.min(start.y, end.y),
      Math.max(start.x, end.x),
      Math.max(start.y, end.y),
    ]);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!bbox) return;
    const result = await action.run(() =>
      api<Scan>(`/scans/${scan.id}/segment`, {
        method: 'POST',
        body: { name, bbox, detection_id: selection.id },
      }),
    );
    if (result) onSaved(result);
  }

  const valid = bbox && bbox[2] - bbox[0] >= 0.008 && bbox[3] - bbox[1] >= 0.008;
  return (
    <Modal
      title="Segment an object region"
      description="Drag a box around one visible product. Leave a little background around the edges."
      onClose={onClose}
    >
      <form onSubmit={submit} className="feature-form">
        <Field label="Product name">
          <input
            value={name}
            maxLength={120}
            onChange={(event) => setName(event.target.value)}
            required
            placeholder="For example, milk"
          />
        </Field>
        <div
          className="feature-segment-canvas"
          onPointerDown={(event) => {
            if (!event.currentTarget.querySelector('img')) return;
            event.preventDefault();
            dragStart.current = point(event);
            event.currentTarget.setPointerCapture(event.pointerId);
            draw(event);
          }}
          onPointerMove={draw}
          onPointerUp={(event) => {
            draw(event);
            dragStart.current = null;
          }}
          onPointerCancel={() => {
            dragStart.current = null;
          }}
        >
          <PrivateImage src={scan.image_url} alt="Select a product region on the original fridge photo" />
          {bbox && (
            <span
              aria-hidden="true"
              className="feature-segment-box"
              style={{
                left: `${100 * bbox[0]}%`,
                top: `${100 * bbox[1]}%`,
                width: `${100 * (bbox[2] - bbox[0])}%`,
                height: `${100 * (bbox[3] - bbox[1])}%`,
              }}
            />
          )}
        </div>
        <details className="feature-details">
          <summary>Enter region edges as percentages</summary>
          <div className="feature-form-grid">
            {(['Left edge', 'Top edge', 'Right edge', 'Bottom edge'] as const).map((label, index) => (
              <Field key={label} label={`${label} (%)`}>
                <input
                  type="number"
                  min="0"
                  max="100"
                  step="0.1"
                  value={bbox ? Number((100 * bbox[index]).toFixed(1)) : ''}
                  onChange={(event) => {
                    const value = Math.max(0, Math.min(1, Number(event.target.value) / 100));
                    setBounds((previous) => {
                      const next: Detection['bbox'] = previous ? [...previous] : [0, 0, 0, 0];
                      next[index] = value;
                      return next;
                    });
                  }}
                />
              </Field>
            ))}
          </div>
        </details>
        <ActionFeedback action={action} />
        <div className="feature-modal-actions">
          <Action secondary onClick={onClose}>
            Cancel
          </Action>
          <Action type="submit" disabled={!valid || !name.trim() || action.pending}>
            <Layers3 size={17} /> {action.pending ? 'Segmenting…' : 'Create region mask'}
          </Action>
        </div>
      </form>
    </Modal>
  );
}

function CaptureCamera({ onCapture, onClose }: { onCapture: (file: File) => void; onClose: () => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    let stopped = false;
    let stream: MediaStream | undefined;
    if (!navigator.mediaDevices?.getUserMedia) {
      setError('This browser cannot preview your camera. Use the camera file picker below.');
      return;
    }

    navigator.mediaDevices
      .getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false })
      .then((result) => {
        if (stopped) {
          result.getTracks().forEach((track) => track.stop());
          return;
        }
        stream = result;
        if (video.current) video.current.srcObject = stream;
      })
      .catch(() => {
        if (!stopped)
          setError(
            'Camera access is unavailable. Use the file picker or allow camera access in your browser.',
          );
      });
    return () => {
      stopped = true;
      stream?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  function takePhoto() {
    if (!video.current) return;
    const canvas = document.createElement('canvas');
    canvas.width = video.current.videoWidth;
    canvas.height = video.current.videoHeight;
    canvas.getContext('2d')?.drawImage(video.current, 0, 0);
    canvas.toBlob(
      (blob) => {
        if (blob) onCapture(new File([blob], `fridge-${Date.now()}.jpg`, { type: 'image/jpeg' }));
      },
      'image/jpeg',
      0.9,
    );
  }

  return (
    <Modal
      title="Take a fridge photo"
      description="Frame the shelves and keep labels facing the camera where practical."
      onClose={onClose}
    >
      <video
        className="feature-scan-image"
        ref={video}
        onLoadedData={() => setReady(true)}
        autoPlay
        muted
        playsInline
        hidden={Boolean(error)}
      />
      <Feedback>{error}</Feedback>
      <div className="feature-modal-actions">
        {error && (
          <label className="feature-button feature-secondary">
            <UploadCloud size={17} /> Camera file picker
            <input
              className="visually-hidden"
              type="file"
              accept="image/*"
              capture="environment"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) onCapture(file);
              }}
            />
          </label>
        )}
        <Action disabled={!ready} onClick={takePhoto}>
          <Camera size={17} /> Capture photo
        </Action>
      </div>
    </Modal>
  );
}

export function FridgePage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const resumeId = params.get('review');
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('');
  const [editor, setEditor] = useState<InventoryItem | 'new' | null>(null);
  const [record, setRecord] = useState<{
    item: InventoryItem;
    mode: 'consume' | 'waste' | 'delete';
  } | null>(null);
  const [camera, setCamera] = useState(false);
  const [scan, setScan] = useState<Scan | null>(null);
  const [automatic, setAutomatic] = useState<AutomaticAnalysis>();
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState('');
  const fileInput = useRef<HTMLInputElement>(null);
  const review = useRef<HTMLDivElement>(null);
  const upload = useAction();
  const invalidate = useInvalidate();
  const automaticPending = automatic?.status === 'pending';
  const scanBusy = upload.pending || automaticPending;
  const status = useData<VisionStatus>('/vision/status');
  const inventory = useData<InventoryItem[]>(
    `/inventory?q=${encodeURIComponent(query)}${filter ? `&status=${filter}` : ''}`,
  );
  const allInventory = useData<InventoryItem[]>('/inventory');
  const scans = useData<Scan[]>('/scans');
  const resume = useData<Scan>(resumeId ? `/scans/${encodeURIComponent(resumeId)}` : null);

  useEffect(() => {
    if (resume.data) {
      setScan(resume.data);
      setTimeout(() => review.current?.scrollIntoView({ behavior: 'smooth' }), 0);
    }
  }, [resume.data]);

  useEffect(() => {
    if (!file) {
      setPreview('');
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function selectFile(value: File) {
    if (scanBusy) return;
    if (resumeId)
      setParams((current) => {
        const next = new URLSearchParams(current);
        next.delete('review');
        return next;
      });
    setCamera(false);
    setFile(value);
  }

  async function uploadFile() {
    if (!file || scanBusy) return;
    const form = new FormData();
    form.append('file', file);
    const result = await upload.run(() => api<Scan>('/scans', { method: 'POST', body: form }), '', false);
    if (!result) return;

    setScan(result);
    setAutomatic({ scanId: result.id, status: 'pending' });
    setFile(undefined);
    setTimeout(() => review.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 0);

    try {
      const analyzed = await analyzePhoto(result.id);
      setScan((current) => (current?.id === analyzed.id ? analyzed : current));
      setAutomatic(undefined);
    } catch (problem) {
      setAutomatic({ scanId: result.id, status: 'failed', error: errorText(problem) || 'Please try again.' });
    } finally {
      void invalidate();
    }
  }

  return (
    <div className="feature-page">
      <FeatureHeader
        title="My Fridge"
        description="Scan your shelves, review what’s visible, and keep your inventory current."
        actions={
          <Action onClick={() => setEditor('new')}>
            <Plus size={18} /> Add product
          </Action>
        }
      />
      <div className="feature-columns fridge-columns">
        <Panel className="upload-panel">
          <PanelHeading
            title="Start a fridge scan"
            description="Upload a clear photo and FridgeMind will look for products automatically."
          />
          <input
            className="visually-hidden"
            tabIndex={-1}
            ref={fileInput}
            type="file"
            accept="image/*"
            disabled={scanBusy}
            onChange={(event) => {
              const next = event.target.files?.[0];
              if (next) selectFile(next);
              event.target.value = '';
            }}
          />
          {preview ? (
            <div className="scan-preview">
              <img className="feature-scan-image" src={preview} alt="Photo preview before upload" />
              <span>{file?.name}</span>
            </div>
          ) : (
            <div
              className="drop-zone"
              onDragOver={(event) => event.preventDefault()}
              onDrop={(event) => {
                event.preventDefault();
                const next = event.dataTransfer.files[0];
                if (next) selectFile(next);
              }}
            >
              <div className="drop-zone-icon">
                <UploadCloud size={24} />
              </div>
              <strong>Drop a fridge photo here</strong>
              <span>JPEG, PNG, or WebP</span>
            </div>
          )}
          <div className="feature-inline">
            {preview ? (
              <>
                <Action onClick={uploadFile} disabled={scanBusy}>
                  <UploadCloud size={17} /> {upload.pending ? 'Uploading…' : 'Upload photo'}
                </Action>
                <Action secondary disabled={scanBusy} onClick={() => setFile(undefined)}>
                  Clear preview
                </Action>
              </>
            ) : (
              <>
                <Action disabled={scanBusy} onClick={() => setCamera(true)}>
                  <Camera size={17} /> Take photo
                </Action>
                <Action secondary disabled={scanBusy} onClick={() => fileInput.current?.click()}>
                  <UploadCloud size={17} /> Choose file
                </Action>
              </>
            )}
          </div>
          <ActionFeedback action={upload} />
        </Panel>
        <Panel className="scan-side-panel">
          <PanelHeading title="Scan tools" description="Model availability for this installation." />
          <QueryState loading={status.isLoading} error={status.error}>
            {status.data &&
              [
                ['detection', 'Object detection'],
                ['container_detection', 'Container detection'],
                ['segmentation', 'Segmentation'],
                ['ocr', 'Printed-date OCR'],
              ].map(([key, label]) => {
                const model = status.data?.[key as keyof VisionStatus];
                if (!model) return null;
                return (
                  <div className="feature-model" key={key}>
                    <div>
                      <strong>{label}</strong>
                      <p>{model.provider || model.detail || 'Unavailable'}</p>
                    </div>
                    <Tag tone={model.available ? 'success' : 'warning'}>
                      {model.available ? 'Ready' : 'Unavailable'}
                    </Tag>
                  </div>
                );
              })}
          </QueryState>
          {!status.data?.detection.available && !status.isLoading && (
            <Feedback tone="info">You can still save photos and enter products manually.</Feedback>
          )}
          <div className="feature-inline">
            <Link className="feature-button feature-secondary" to="/history">
              <Clock3 size={16} /> Scan history <ChevronRight size={15} />
            </Link>
            {scans.data?.find((entry) => !entry.confirmed_at) && (
              <Action
                secondary
                disabled={scanBusy}
                onClick={() => {
                  setScan(scans.data?.find((entry) => !entry.confirmed_at) ?? null);
                  setFile(undefined);
                  setTimeout(() => review.current?.scrollIntoView({ behavior: 'smooth' }), 0);
                }}
              >
                Resume latest scan
              </Action>
            )}
          </div>
        </Panel>
      </div>
      <div className="feature-review-anchor" ref={review}>
        {resumeId && !scan && <QueryState loading={resume.isLoading} error={resume.error} />}
        {scan && (
          <ReviewScan
            key={`${scan.id}-${automaticPending ? 'pending' : 'review'}`}
            scan={scan}
            inventory={allInventory.data ?? []}
            onUpdate={setScan}
            automaticPending={automaticPending}
            automaticError={
              automatic?.scanId === scan.id && automatic.status === 'failed' ? automatic.error : undefined
            }
          />
        )}
      </div>
      <Panel>
        <PanelHeading
          title="Current inventory"
          description={`${allInventory.data?.length ?? 0} tracked products`}
        />
        <div className="feature-filter-row">
          <Field label="Search products">
            <span className="feature-search">
              <Search size={17} />
              <input
                type="search"
                placeholder="Search your fridge"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </span>
          </Field>
          <Select label="Freshness" value={filter} onChange={setFilter} options={statuses} />
        </div>
        <QueryState loading={inventory.isLoading} error={inventory.error}>
          {!inventory.data?.length ? (
            <Blank
              title={query || filter ? 'No matching products' : 'Your fridge is empty'}
              description={
                query || filter
                  ? 'Try a different search or freshness status.'
                  : 'Upload a scan or add a product manually.'
              }
              icon={<PackagePlus size={24} />}
            />
          ) : (
            <div className="feature-table-scroll">
              <table className="feature-table">
                <thead>
                  <tr>
                    <th>Product</th>
                    <th>In stock</th>
                    <th>Location</th>
                    <th>Freshness</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {inventory.data.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <strong>{item.name}</strong>
                        <small>{item.category}</small>
                      </td>
                      <td>{displayQuantity(item.quantity, item.unit, user?.preferences.units)}</td>
                      <td>{item.location || '—'}</td>
                      <td>
                        <Status value={item.status} />
                        <small>{calendarDate(item.expiry_date)}</small>
                      </td>
                      <td>
                        <div className="feature-inline compact">
                          <Action
                            secondary
                            iconOnly
                            label={`Edit ${item.name}`}
                            onClick={() => setEditor(item)}
                          >
                            <Pencil size={15} />
                          </Action>
                          <Action
                            secondary
                            iconOnly
                            label={`Remove ${item.name}`}
                            onClick={() => setRecord({ item, mode: 'delete' })}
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
        </QueryState>
      </Panel>
      {camera && <CaptureCamera onCapture={selectFile} onClose={() => setCamera(false)} />}
      {editor && (
        <InventoryEditor item={editor === 'new' ? undefined : editor} onClose={() => setEditor(null)} />
      )}
      {record && <RecordInventoryAction {...record} onClose={() => setRecord(null)} />}
    </div>
  );
}
