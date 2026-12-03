import { useState, type FormEvent } from 'react';
import {
  ArrowLeftRight,
  Camera,
  GalleryVerticalEnd,
  History,
  Image,
  Layers3,
  LayoutGrid,
  ScanLine,
  Sparkles,
} from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';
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
  titleCase,
  useAction,
} from './feature-kit';
import { detectionTitle, type Scan, type VisionStatus } from './data';
import { PrivateImage, ScanImage, formatConfidence } from './fridge';

type Delta = { name: string; unit?: string; before: unknown; after: unknown };
type Comparison = {
  left: Scan;
  right: Scan;
  added: Delta[];
  missing: Delta[];
  changed: Delta[];
  unchanged: Delta[];
};

function deltaQuantity(value: unknown): string {
  if (typeof value === 'number') return quantity(value);
  if (typeof value === 'string') return value;
  if (value && typeof value === 'object' && 'quantity' in value && typeof value.quantity === 'number') {
    return `${quantity(value.quantity)}${'unit' in value && typeof value.unit === 'string' ? ` ${value.unit}` : ''}`;
  }
  return '—';
}

function Changes({ comparison }: { comparison: Comparison }) {
  const groups = [
    { id: 'added', title: 'Newly visible', tone: 'success' },
    { id: 'missing', title: 'No longer visible', tone: 'warning' },
    { id: 'changed', title: 'Quantity changed', tone: 'info' },
    { id: 'unchanged', title: 'Unchanged', tone: 'neutral' },
  ] as const;
  return (
    <div className="feature-metrics four">
      {groups.map((group) => (
        <div key={group.id} className="feature-stat feature-change-stat">
          <Tag tone={group.tone}>{group.title}</Tag>
          <strong>{comparison[group.id]?.length ?? 0}</strong>
          {comparison[group.id]?.length > 0 && (
            <ul>
              {comparison[group.id].map((item, index) => (
                <li key={`${item.name}-${index}`}>
                  <b>{item.name}</b>
                  {group.id === 'changed' ? (
                    <small>
                      {deltaQuantity(item.before)} to {deltaQuantity(item.after)} {item.unit}
                    </small>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </div>
      ))}
    </div>
  );
}

export function ScanHistoryPage() {
  const [params, setParams] = useSearchParams();
  const [left, setLeft] = useState('');
  const [right, setRight] = useState('');
  const [compare, setCompare] = useState<{ left: string; right: string }>();
  const [view, setView] = useState<'original' | 'detection' | 'segmentation'>('original');
  const scans = useData<Scan[]>('/scans');
  const list = scans.data ?? [];
  const current = params.get('scan') ? list.find((scan) => String(scan.id) === params.get('scan')) : list[0];
  const comparison = useData<Comparison>(
    compare ? `/scans/compare?left=${compare.left}&right=${compare.right}` : null,
  );
  const choice = (scan: Scan) => ({
    value: String(scan.id),
    label: `${calendarDate(scan.created_at)} · ${scan.filename}`,
  });
  const options = list.filter((scan) => scan.confirmed_at).map(choice);

  function choose(scan: Scan) {
    setView('original');
    setParams({ scan: String(scan.id) });
  }

  return (
    <div className="feature-page">
      <FeatureHeader
        title="Scan History"
        description="Revisit your fridge over time and compare what was visible in two photos."
        actions={
          <Link className="feature-button" to="/fridge">
            <Camera size={17} /> New scan
          </Link>
        }
      />
      <QueryState loading={scans.isLoading} error={scans.error}>
        {!list.length ? (
          <Panel>
            <Blank
              title="Your scan history starts with a photo"
              description="Upload a fridge photo to build a visual timeline."
              icon={<History size={25} />}
              action={
                <Link className="feature-button" to="/fridge">
                  Start a scan
                </Link>
              }
            />
          </Panel>
        ) : (
          <>
            <div className="feature-columns feature-scan-columns">
              <Panel>
                <PanelHeading
                  title="Timeline"
                  description={`${list.length} saved ${list.length === 1 ? 'scan' : 'scans'}`}
                  action={<GalleryVerticalEnd size={21} />}
                />
                <div className="feature-timeline">
                  {list.map((scan) => (
                    <button
                      className={`feature-timeline-item ${scan.id === current?.id ? 'active' : ''}`}
                      type="button"
                      onClick={() => choose(scan)}
                      key={scan.id}
                    >
                      <span className="feature-timeline-marker" />
                      <span>
                        <strong>{calendarDate(scan.created_at)}</strong>
                        <small>
                          {scan.detections.length} detections · {scan.filename}
                        </small>
                      </span>
                      <Tag tone={scan.confirmed_at ? 'success' : 'neutral'}>
                        {scan.confirmed_at ? 'Confirmed' : titleCase(scan.status)}
                      </Tag>
                    </button>
                  ))}
                </div>
              </Panel>
              {current && (
                <Panel>
                  <PanelHeading
                    title={calendarDate(current.created_at)}
                    description={current.filename}
                    action={
                      <div className="feature-inline">
                        {!current.confirmed_at && (
                          <Link className="feature-button" to={`/fridge?review=${current.id}`}>
                            <ScanLine size={16} /> Resume review
                          </Link>
                        )}
                        <Link className="feature-button feature-secondary" to={`/space?scan=${current.id}`}>
                          <LayoutGrid size={16} /> Explore space
                        </Link>
                      </div>
                    }
                  />
                  <div className="scan-view-tabs">
                    {(['original', 'detection', 'segmentation'] as const).map((key) => (
                      <Action
                        key={key}
                        secondary={key !== view}
                        disabled={
                          (key === 'detection' &&
                            (!current.detection_url ||
                              !current.detections.some((detection) => detection.bbox?.length === 4))) ||
                          (key === 'segmentation' &&
                            (!current.segmentation_url ||
                              !current.detections.some((detection) => detection.has_mask)))
                        }
                        onClick={() => setView(key)}
                      >
                        {titleCase(key)}
                      </Action>
                    ))}
                  </div>
                  <ScanImage scan={current} view={view} />
                  {!!current.detections.length && (
                    <div className="feature-inline feature-after-image">
                      {current.detections.map((detection) => {
                        const container = detection.observation_type === 'container';
                        const label = detectionTitle(detection);
                        const confirmedContents =
                          container &&
                          detection.inventory_id &&
                          detection.name.toLowerCase() !== label.toLowerCase()
                            ? detection.name
                            : undefined;
                        return (
                          <Tag key={detection.id} tone={container ? 'neutral' : 'info'}>
                            {container ? 'Container · ' : ''}
                            {label} ·{' '}
                            {confirmedContents ?? formatConfidence(detection.confidence, detection.source)}
                          </Tag>
                        );
                      })}
                    </div>
                  )}
                </Panel>
              )}
            </div>
            <Panel>
              <PanelHeading
                title="Compare two scans"
                description="A product may be hidden or outside the frame even when it remains in your fridge."
                action={<ArrowLeftRight size={22} />}
              />
              {options.length < 2 ? (
                <Blank
                  title="Two confirmed scans are needed"
                  description="Confirm inventory observations for a second photo before comparing."
                  icon={<Layers3 size={24} />}
                />
              ) : (
                <>
                  <form
                    className="feature-filter-row feature-compare-controls"
                    onSubmit={(event) => {
                      event.preventDefault();
                      setCompare({ left: left || options[1].value, right: right || options[0].value });
                    }}
                  >
                    <Select
                      label="Earlier scan"
                      value={left || options[1].value}
                      options={options}
                      onChange={setLeft}
                    />
                    <Select
                      label="Later scan"
                      value={right || options[0].value}
                      options={options}
                      onChange={setRight}
                    />
                    <Action
                      type="submit"
                      disabled={(left || options[1].value) === (right || options[0].value)}
                    >
                      <ArrowLeftRight size={17} /> Compare scans
                    </Action>
                  </form>
                  {compare && (
                    <QueryState loading={comparison.isLoading} error={comparison.error}>
                      {comparison.data && (
                        <div className="feature-form">
                          <div className="feature-compare-images">
                            {[comparison.data.left, comparison.data.right].map((scan, index) => (
                              <div key={scan.id}>
                                <strong>
                                  {index === 0 ? 'Earlier' : 'Later'} · {calendarDate(scan.created_at)}
                                </strong>
                                <ScanImage scan={scan} />
                              </div>
                            ))}
                          </div>
                          <Changes comparison={comparison.data} />
                          <Feedback tone="info">
                            Check changes against the current inventory before adjusting quantities or
                            recording consumption.
                          </Feedback>
                        </div>
                      )}
                    </QueryState>
                  )}
                </>
              )}
            </Panel>
          </>
        )}
      </QueryState>
    </div>
  );
}

type Shelf = {
  label: string;
  occupancy: number | null;
  crowded?: boolean;
  unused?: number | null;
  bounds: number[];
};
type SpaceResult = {
  image_url: string;
  overlay_url: string;
  shelves: Shelf[];
  suggestions: string[];
  method: string;
};
export type GeneratedImage = {
  id: number;
  kind: string;
  prompt: string;
  provider: string;
  image_url: string;
  illustrative: boolean;
  created_at: string;
};

export function GeneratedGallery({ images, emptyText }: { images?: GeneratedImage[]; emptyText: string }) {
  return images?.length ? (
    <div className="feature-generated-grid">
      {images.map((image) => (
        <figure className="feature-generated" key={image.id}>
          <PrivateImage
            src={image.image_url}
            alt={`Illustrative ${titleCase(image.kind).toLowerCase()} concept`}
          />
          <figcaption>
            <Tag tone="info">Illustrative concept</Tag>
            <strong>{image.prompt}</strong>
            <small>
              {image.provider} · {calendarDate(image.created_at)}
            </small>
          </figcaption>
        </figure>
      ))}
    </div>
  ) : (
    <Blank title="Your concepts will appear here" description={emptyText} icon={<Image size={24} />} />
  );
}

export function SpacePage() {
  const [params, setParams] = useSearchParams();
  const [view, setView] = useState<'overlay' | 'original'>('overlay');
  const [suggestion, setSuggestion] = useState('');
  const [mode, setMode] = useState('organization');
  const scans = useData<Scan[]>('/scans');
  const scanId = params.get('scan') || String(scans.data?.[0]?.id ?? '');
  const result = useData<SpaceResult>(scanId ? `/space-optimizer/${scanId}` : null);
  const model = useData<VisionStatus>('/vision/status');
  const concepts = useData<GeneratedImage[]>('/image-generation');
  const generated = concepts.data?.filter((item) => !item.kind.startsWith('recipe'));
  const action = useAction();
  const suggestions = result.data?.suggestions ?? [];
  const prompt = suggestion || suggestions[0] || '';

  function generate(event: FormEvent) {
    event.preventDefault();
    if (!scanId || !prompt.trim()) return;
    void action.run(
      () =>
        api<GeneratedImage>('/image-generation', {
          method: 'POST',
          body: { kind: mode, prompt, scan_id: Number(scanId) },
        }),
      'Illustrative kitchen concept saved.',
    );
  }

  return (
    <div className="feature-page">
      <FeatureHeader
        title="Space Optimizer"
        description="See how your shelves are used and explore a more practical arrangement."
        actions={
          <Link className="feature-button feature-secondary" to="/fridge">
            <ScanLine size={17} /> Open My Fridge
          </Link>
        }
      />
      <QueryState loading={scans.isLoading} error={scans.error}>
        {!scans.data?.length ? (
          <Panel>
            <Blank
              title="Start with a shelf photo"
              description="A saved scan gives the optimizer a view of your shelves."
              icon={<LayoutGrid size={24} />}
              action={
                <Link className="feature-button" to="/fridge">
                  Add a fridge scan
                </Link>
              }
            />
          </Panel>
        ) : (
          <>
            <div className="feature-columns fridge-columns">
              <Panel>
                <PanelHeading
                  title="Shelf occupancy"
                  description="The estimate uses the areas visible in the photo."
                />
                <Select
                  label="Fridge scan"
                  value={scanId}
                  onChange={(value) => {
                    setParams({ scan: value });
                    setSuggestion('');
                  }}
                  options={(scans.data ?? []).map((scan) => ({
                    value: String(scan.id),
                    label: `${calendarDate(scan.created_at)} · ${scan.filename}`,
                  }))}
                />
                <div className="scan-view-tabs">
                  <Action secondary={view !== 'overlay'} onClick={() => setView('overlay')}>
                    <Layers3 size={17} /> Shelf overlay
                  </Action>
                  <Action secondary={view !== 'original'} onClick={() => setView('original')}>
                    <Image size={17} /> Original
                  </Action>
                </div>
                <QueryState loading={result.isLoading} error={result.error}>
                  {result.data && (
                    <>
                      <PrivateImage
                        src={view === 'overlay' ? result.data.overlay_url : result.data.image_url}
                        alt={
                          view === 'overlay'
                            ? 'Fridge shelf boundaries and visible product locations'
                            : 'Original fridge scan'
                        }
                      />
                      <p className="feature-secondary-text feature-after-image">{result.data.method}</p>
                    </>
                  )}
                </QueryState>
              </Panel>
              <Panel>
                <PanelHeading
                  title="Organization suggestions"
                  description="Use the image as a guide to reorganize visible shelf areas."
                />
                <QueryState loading={result.isLoading} error={result.error}>
                  {result.data?.shelves.map((shelf) => {
                    const occupied = shelf.occupancy;
                    return (
                      <div className="feature-meter" key={shelf.label}>
                        <div>
                          <strong>{shelf.label}</strong>
                          <Tag tone={occupied == null ? 'neutral' : shelf.crowded ? 'warning' : 'success'}>
                            {occupied == null
                              ? 'Occupancy unavailable'
                              : `${quantity(occupied)}% visible occupancy`}
                          </Tag>
                        </div>
                        {occupied != null && (
                          <>
                            <meter
                              min={0}
                              max={100}
                              value={occupied}
                              aria-label={`${shelf.label} occupancy`}
                            />
                            <small className="feature-secondary-text">
                              {shelf.unused == null ? '' : `${quantity(shelf.unused)}% visible free area`}
                            </small>
                          </>
                        )}
                      </div>
                    );
                  })}
                  {suggestions.length > 0 && (
                    <fieldset className="feature-suggestions">
                      <legend>Choose an arrangement idea</legend>
                      {suggestions.map((text) => (
                        <label className={`feature-suggestion ${prompt === text ? 'active' : ''}`} key={text}>
                          <input
                            type="radio"
                            name="suggestion"
                            value={text}
                            checked={prompt === text}
                            onChange={() => setSuggestion(text)}
                          />
                          <span>{text}</span>
                        </label>
                      ))}
                    </fieldset>
                  )}
                </QueryState>
              </Panel>
            </div>
            <Panel>
              <PanelHeading
                title="Visual concept studio"
                description="Explore an illustrative arrangement based on your chosen suggestion."
                action={<Sparkles size={22} className="feature-terra" />}
              />
              {model.data?.image_generation && (
                <Feedback tone="info">{model.data.image_generation.detail}</Feedback>
              )}
              <form className="feature-form" onSubmit={generate}>
                <div className="feature-form-grid">
                  <Field label="Arrangement idea">
                    <input
                      value={prompt}
                      onChange={(event) => setSuggestion(event.target.value)}
                      maxLength={600}
                    />
                  </Field>
                  <Select
                    label="Concept type"
                    value={mode}
                    options={[
                      { value: 'organization', label: 'Organization mockup' },
                      { value: 'before_after', label: 'Before and after concept' },
                    ]}
                    onChange={setMode}
                  />
                </div>
                <div>
                  <Action type="submit" disabled={!prompt.trim() || action.pending}>
                    <Sparkles size={17} /> {action.pending ? 'Creating concept…' : 'Create visual concept'}
                  </Action>
                </div>
              </form>
              <ActionFeedback action={action} />
              <QueryState loading={concepts.isLoading} error={concepts.error}>
                <GeneratedGallery
                  images={generated}
                  emptyText="Choose an arrangement and create a concept to compare ideas."
                />
              </QueryState>
            </Panel>
          </>
        )}
      </QueryState>
    </div>
  );
}
