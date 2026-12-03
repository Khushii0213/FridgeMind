import { useEffect, useRef, useState } from 'react';
import {
  CalendarDays,
  Camera,
  CircleAlert,
  ClipboardCheck,
  FlameKindling,
  Leaf,
  Pencil,
  ScanText,
  Trash2,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { api, useData } from '../lib/api';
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
  calendarDate,
  quantity,
  useAction,
} from './feature-kit';
import { dateSources, statuses, type InventoryItem } from './data';
import { InventoryEditor, RecordInventoryAction, Status } from './fridge';

type OcrDate = { date: string; raw: string; kind: string; ambiguous?: boolean };
type OcrResult = { text: string; provider: string; candidates: OcrDate[] };
type Freshness = {
  items: InventoryItem[];
  counts: Record<string, number>;
  shelf_life: Record<string, number>;
};

export function FreshnessPage() {
  const [filter, setFilter] = useState('');
  const [sort, setSort] = useState('expiry');
  const [photo, setPhoto] = useState<File>();
  const [preview, setPreview] = useState('');
  const [selected, setSelected] = useState('');
  const [ocr, setOcr] = useState<OcrResult>();
  const [editor, setEditor] = useState<{ item: InventoryItem; printed?: OcrDate } | null>(null);
  const [record, setRecord] = useState<{ item: InventoryItem; mode: 'consume' | 'waste' } | null>(null);
  const photoInput = useRef<HTMLInputElement>(null);
  const action = useAction();
  const freshness = useData<Freshness>('/freshness');
  const ordered = [...(freshness.data?.items ?? [])]
    .filter((item) => !filter || item.status === filter)
    .sort((left, right) => {
      if (sort === 'name') return left.name.localeCompare(right.name);
      if (sort === 'quantity') return right.quantity - left.quantity;
      return (left.days_left ?? Number.MAX_SAFE_INTEGER) - (right.days_left ?? Number.MAX_SAFE_INTEGER);
    });
  const recent = ordered
    .filter((item) => item.quantity > 0 && ['use_soon', 'expiring'].includes(item.status))
    .slice(0, 3);
  const inventory = freshness.data?.items ?? [];

  useEffect(() => {
    if (!photo) {
      setPreview('');
      return;
    }
    const url = URL.createObjectURL(photo);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [photo]);

  async function readDate() {
    if (!photo) return;
    const body = new FormData();
    body.set('file', photo);
    setOcr(undefined);
    const result = await action.run(
      () => api<OcrResult>('/freshness/ocr', { method: 'POST', body }),
      '',
      false,
    );
    if (result) setOcr(result);
  }

  return (
    <div className="feature-page">
      <FeatureHeader
        title="Freshness Tracker"
        description="Stay ahead of printed dates and make a plan for the food to use first."
        actions={
          <Link className="feature-button feature-secondary" to="/recipes?rescue=true">
            <Leaf size={17} /> Rescue my food
          </Link>
        }
      />
      <div className="feature-metrics five">
        {statuses.slice(1).map((status) => (
          <button
            type="button"
            className={`feature-stat ${filter === status.value ? 'active' : ''}`}
            key={status.value}
            onClick={() => setFilter((current) => (current === status.value ? '' : status.value))}
          >
            <Status value={status.value} />
            <strong>{freshness.data?.counts[status.value] ?? 0}</strong>
          </button>
        ))}
      </div>
      <div className="feature-columns fridge-columns">
        <Panel>
          <PanelHeading
            title="Use these first"
            description="Prioritized by the dates in your inventory."
            action={<FlameKindling size={22} className="feature-terra" />}
          />
          {!recent.length ? (
            <Blank
              title="Nothing to prioritize right now"
              description="Items marked Use soon or Expiring will appear here."
              icon={<Leaf size={25} />}
            />
          ) : (
            recent.map((item) => (
              <div className="feature-item-row" key={item.id}>
                <div className="feature-row-icon">
                  <CalendarDays size={19} />
                </div>
                <div>
                  <strong>{item.name}</strong>
                  <small>
                    {quantity(item.quantity)} {item.unit} · {calendarDate(item.expiry_date)}
                  </small>
                </div>
                <Status value={item.status} />
              </div>
            ))
          )}
        </Panel>
        <Panel>
          <PanelHeading
            title="Read a printed date"
            description="Photograph a sharp, well-lit date stamp on the package."
            action={<ScanText size={23} className="feature-terra" />}
          />
          <input
            type="file"
            tabIndex={-1}
            ref={photoInput}
            className="visually-hidden"
            accept="image/*"
            onChange={(event) => {
              setPhoto(event.target.files?.[0]);
              setOcr(undefined);
            }}
          />
          <div className="feature-inline">
            <Action secondary onClick={() => photoInput.current?.click()}>
              <Camera size={17} /> {photo ? 'Change photo' : 'Choose packaging photo'}
            </Action>
            {photo && (
              <Action onClick={readDate} disabled={action.pending}>
                <ScanText size={17} /> {action.pending ? 'Reading…' : 'Read date'}
              </Action>
            )}
          </div>
          {preview && (
            <img
              className="feature-scan-image feature-ocr-preview"
              src={preview}
              alt="Packaging date photo selected for OCR"
            />
          )}
          {photo && <p className="feature-secondary-text">{photo.name}</p>}
          <ActionFeedback action={action} />
          {ocr && (
            <div className="feature-form">
              <p className="feature-secondary-text">
                Read with {ocr.provider}. Check each date against the package before saving.
              </p>
              {ocr.candidates.length ? (
                <>
                  <Select
                    label="Apply to product"
                    value={selected}
                    onChange={setSelected}
                    options={[
                      { value: '', label: 'Select inventory product' },
                      ...inventory.map((item) => ({ value: String(item.id), label: item.name })),
                    ]}
                  />
                  {ocr.candidates.map((candidate, index) => (
                    <div className="feature-item-row" key={`${candidate.date}-${index}`}>
                      <div>
                        <strong>{calendarDate(candidate.date)}</strong>
                        <small>
                          {candidate.raw}
                          {candidate.ambiguous ? ' · ambiguous date order' : ''}
                        </small>
                      </div>
                      <Action
                        secondary
                        disabled={!selected}
                        onClick={() => {
                          const item = inventory.find((product) => String(product.id) === selected);
                          if (item) setEditor({ item, printed: candidate });
                        }}
                      >
                        <ClipboardCheck size={16} /> Review date
                      </Action>
                    </div>
                  ))}
                </>
              ) : (
                <Feedback tone="info">
                  A date could not be identified. Try a closer photo or enter the date manually.
                </Feedback>
              )}
              {ocr.text && (
                <details className="feature-details">
                  <summary>Recognized text</summary>
                  <p>{ocr.text}</p>
                </details>
              )}
            </div>
          )}
        </Panel>
      </div>
      <Panel>
        <PanelHeading
          title="Freshness by product"
          description="Printed, user-entered, and estimated dates are labeled separately."
        />
        <Feedback tone="info">
          A photo can help read a printed date. Freshness statuses are date-based estimates, and food
          safety requires your own assessment.
        </Feedback>
        <div className="feature-filter-row">
          <Select label="Status" value={filter} onChange={setFilter} options={statuses} />
          <Select
            label="Sort by"
            value={sort}
            onChange={setSort}
            options={[
              { value: 'expiry', label: 'Date, earliest first' },
              { value: 'name', label: 'Product name' },
              { value: 'quantity', label: 'Quantity, highest first' },
            ]}
          />
        </div>
        <QueryState loading={freshness.isLoading} error={freshness.error}>
          {!ordered.length ? (
            <Blank
              title="No products to display"
              description="Add products from My Fridge or select a different status."
              action={
                <Link className="feature-button feature-secondary" to="/fridge">
                  Open My Fridge
                </Link>
              }
            />
          ) : (
            <div className="feature-table-scroll">
              <table className="feature-table">
                <thead>
                  <tr>
                    <th>Product</th>
                    <th>Freshness</th>
                    <th>Tracked date</th>
                    <th>Storage</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {ordered.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <strong>{item.name}</strong>
                        <small>
                          {quantity(item.quantity)} {item.unit}
                        </small>
                      </td>
                      <td>
                        <Status value={item.status} />
                      </td>
                      <td>
                        <strong>{calendarDate(item.expiry_date)}</strong>
                        <small>
                          {dateSources[item.date_source] ?? item.date_source}
                          {item.expiry_kind === 'best_before' && ' · Best before'}
                        </small>
                      </td>
                      <td>
                        {item.location || '—'}
                        <small>{item.storage}</small>
                      </td>
                      <td>
                        <div className="feature-inline compact">
                          <Action
                            secondary
                            iconOnly
                            label={`Edit ${item.name} dates`}
                            onClick={() => setEditor({ item })}
                          >
                            <Pencil size={15} />
                          </Action>
                          {item.quantity > 0 && (
                            <>
                              <Action
                                secondary
                                iconOnly
                                label={`Record consumption of ${item.name}`}
                                onClick={() => setRecord({ item, mode: 'consume' })}
                              >
                                <ClipboardCheck size={15} />
                              </Action>
                              <Action
                                secondary
                                iconOnly
                                label={`Record waste for ${item.name}`}
                                onClick={() => setRecord({ item, mode: 'waste' })}
                              >
                                <Trash2 size={15} />
                              </Action>
                            </>
                          )}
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
      {freshness.data?.shelf_life && (
        <Panel>
          <PanelHeading
            title="Estimated shelf-life references"
            description="Use a reference as a starting point. Edit each product to adjust its estimated storage life."
            action={<CircleAlert size={21} className="feature-terra" />}
          />
          <div className="feature-inline">
            {Object.entries(freshness.data.shelf_life).map(([item, days]) => (
              <Tag key={item}>
                {item} · {days} days
              </Tag>
            ))}
          </div>
        </Panel>
      )}
      {editor && <InventoryEditor {...editor} onClose={() => setEditor(null)} />}
      {record && <RecordInventoryAction {...record} onClose={() => setRecord(null)} />}
    </div>
  );
}
