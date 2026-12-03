import { useState, type FormEvent } from 'react';
import {
  CalendarDays,
  Check,
  ChefHat,
  CircleGauge,
  ClipboardList,
  Clock3,
  CookingPot,
  Leaf,
  Minus,
  PackagePlus,
  Plus,
  Search,
  ShoppingBasket,
  ShoppingCart,
  Sparkles,
  Trash2,
  Utensils,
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
import { GeneratedGallery, type GeneratedImage } from './scans';

type Ingredient = {
  name: string;
  quantity: number;
  unit: string;
  substitute?: string | null;
  available: number | boolean;
};
type Recipe = {
  id: number;
  name: string;
  description: string;
  cuisine: string;
  difficulty: string;
  minutes: number;
  diet: string | string[];
  tags: string[];
  image?: string;
  ingredients: Ingredient[];
  instructions: string[];
  match_percent: number;
  missing: unknown[];
  used: unknown[];
  rescued: unknown[];
  remaining: unknown[];
  potential_waste_reduction?: number;
};
type CookRecord = {
  id: number;
  recipe_name?: string;
  name?: string;
  recipe?: { name: string } | string;
  cooked_at?: string;
  created_at?: string;
  items?: unknown[];
  deduced?: unknown[];
};

const recipeImages: Record<string, string> = {
  'chickpea salad': '/market/chickpea-salad.webp',
  'palak paneer': '/market/palak-paneer.webp',
  'tomato pasta': '/market/tomato-pasta.webp',
  shakshuka: '/market/shakshuka.webp',
};

function recipeImage(recipe: Recipe) {
  return (
    recipe.image ||
    Object.entries(recipeImages).find(([key]) => recipe.name.toLowerCase().includes(key))?.[1]
  );
}

function recipeNames(values: unknown[] | undefined): string[] {
  return (values ?? []).flatMap((value) => {
    if (typeof value === 'string') return [value];
    if (value && typeof value === 'object' && 'name' in value && typeof value.name === 'string')
      return [value.name];
    return [];
  });
}

function ingredientLabel(ingredient: Ingredient) {
  if (typeof ingredient.available === 'boolean') return ingredient.available ? 'In fridge' : 'Missing';
  return `${quantity(ingredient.available)} ${ingredient.unit} available`;
}

function RecipeCard({ recipe, onOpen }: { recipe: Recipe; onOpen: () => void }) {
  const image = recipeImage(recipe);
  const ratio = Math.max(0, Math.min(100, recipe.match_percent));
  return (
    <Panel className="feature-card-tile recipe-tile">
      <div className="feature-food-photo recipe-photo">
        {image ? <img src={image} alt="" loading="lazy" /> : <ChefHat size={45} />}
        <span className="feature-photo-label">
          <Tag tone={ratio >= 70 ? 'success' : 'neutral'}>{Math.round(ratio)}% ingredient match</Tag>
        </span>
      </div>
      <div className="feature-tile-content">
        <div className="feature-inline feature-tile-meta">
          <span>{recipe.cuisine}</span>
          <span>
            <Clock3 size={15} /> {recipe.minutes} min
          </span>
          <span>
            <CircleGauge size={15} /> {titleCase(recipe.difficulty)}
          </span>
        </div>
        <h2>{recipe.name}</h2>
        <p>{recipe.description}</p>
        {!!recipe.rescued?.length && (
          <Tag tone="warning">
            <Leaf size={13} /> Use soon ·{' '}
            {recipeNames(recipe.rescued).join(', ') || `${recipe.rescued.length} ingredients`}
          </Tag>
        )}
        <div className="feature-tile-footer">
          <span>{recipe.missing?.length || 'No'} missing</span>
          <Action secondary onClick={onOpen}>
            View recipe
          </Action>
        </div>
      </div>
    </Panel>
  );
}

function RecipeDetail({ recipe, onClose }: { recipe: Recipe; onClose: () => void }) {
  const [confirm, setConfirm] = useState(false);
  const [requestId] = useState(() => crypto.randomUUID());
  const [kind, setKind] = useState('recipe');
  const [cooked, setCooked] = useState(false);
  const action = useAction();
  const generate = useAction();
  const gallery = useData<GeneratedImage[]>('/image-generation');
  const recipeConcepts = gallery.data?.filter(
    (image) =>
      image.kind.startsWith('recipe') && image.prompt.toLowerCase().includes(recipe.name.toLowerCase()),
  );
  const rescueNames = recipeNames(recipe.rescued);
  const used = recipeNames(recipe.used);
  const missing = recipeNames(recipe.missing);
  const remaining = recipeNames(recipe.remaining);

  async function cook() {
    const result = await action.run(
      () =>
        api(`/recipes/${recipe.id}/cook`, {
          method: 'POST',
          body: { confirm: true, request_id: requestId },
        }),
      'Cooking recorded. Available ingredients were updated.',
    );
    if (result) {
      setCooked(true);
      setConfirm(false);
    }
  }

  function generateVisual() {
    const description =
      kind === 'recipe_presentation'
        ? 'A plated serving presentation concept for'
        : 'An illustrative recipe photograph of';
    const prompt = `${description} ${recipe.name}. Use these ingredients as reference: ${recipe.ingredients.map((ingredient) => ingredient.name).join(', ')}.`;
    void generate.run(
      () => api('/image-generation', { method: 'POST', body: { kind, prompt, recipe_id: recipe.id } }),
      'Illustrative recipe concept saved.',
    );
  }

  return (
    <Modal title={recipe.name} description={recipe.description} onClose={onClose}>
      <div className="feature-form">
        {recipeImage(recipe) && (
          <img className="feature-recipe-detail-img" src={recipeImage(recipe)} alt={recipe.name} />
        )}
        <div className="feature-inline">
          <Tag>{recipe.cuisine}</Tag>
          <Tag>{recipe.minutes} min</Tag>
          <Tag>{titleCase(recipe.difficulty)}</Tag>
          <Tag tone="success">{Math.round(recipe.match_percent)}% match</Tag>
          {(Array.isArray(recipe.diet) ? recipe.diet : [recipe.diet]).filter(Boolean).map((diet) => (
            <Tag key={diet}>{titleCase(diet)}</Tag>
          ))}
        </div>
        <div className="feature-form-grid recipe-detail-columns">
          <section>
            <h3>Ingredients</h3>
            {recipe.ingredients.map((item, index) => (
              <div className="feature-ingredient" key={`${item.name}-${index}`}>
                <strong>{item.name}</strong>
                <span>
                  {quantity(item.quantity)} {item.unit}
                </span>
                <small>
                  {ingredientLabel(item)}
                  {item.substitute ? ` · Substitute: ${item.substitute}` : ''}
                </small>
              </div>
            ))}
          </section>
          <section>
            <h3>Preparation</h3>
            <ol className="feature-instructions">
              {recipe.instructions.map((step, index) => (
                <li key={index}>{step}</li>
              ))}
            </ol>
          </section>
        </div>
        <div className="feature-recipe-summary">
          <div>
            <strong>Products used</strong>
            <small>{used.length ? used.join(', ') : 'No matching stock'}</small>
          </div>
          <div>
            <strong>Products remaining</strong>
            <small>
              {remaining.length ? remaining.join(', ') : 'No remaining stock from matched products'}
            </small>
          </div>
          <div>
            <strong>Missing ingredients</strong>
            <small>{missing.length ? missing.join(', ') : 'Ready from your fridge'}</small>
          </div>
          <div>
            <strong>Potential food saved</strong>
            <small>
              {rescueNames.length
                ? `${rescueNames.length} use-soon products · ${rescueNames.join(', ')}`
                : 'No use-soon products in this recipe'}
            </small>
          </div>
        </div>
        {confirm && (
          <Feedback tone="info">
            FridgeMind will deduct the amount available for each matching ingredient. Confirm that you’ve
            cooked this recipe.
          </Feedback>
        )}
        <ActionFeedback action={action} />
        <div className="feature-inline">
          {confirm ? (
            <>
              <Action disabled={action.pending} onClick={cook}>
                <Check size={17} /> Confirm and deduct
              </Action>
              <Action secondary onClick={() => setConfirm(false)}>
                Cancel
              </Action>
            </>
          ) : (
            <Action disabled={cooked} onClick={() => setConfirm(true)}>
              <CookingPot size={17} /> {cooked ? 'Cooking recorded' : 'Mark as cooked'}
            </Action>
          )}
          {missing.length > 0 && (
            <Link
              className="feature-button feature-secondary"
              to={`/marketplace?q=${encodeURIComponent(missing[0])}`}
            >
              <ShoppingBasket size={17} /> Shop missing ingredients
            </Link>
          )}
        </div>
        <section className="feature-recipe-studio">
          <PanelHeading
            title="Recipe visual studio"
            description="Make an illustrative serving or presentation concept."
            action={<Sparkles size={21} className="feature-terra" />}
          />
          <div className="feature-filter-row feature-align-end">
            <Select
              label="Visual style"
              value={kind}
              onChange={setKind}
              options={[
                { value: 'recipe', label: 'Recipe illustration' },
                { value: 'recipe_presentation', label: 'Presentation concept' },
              ]}
            />
            <Action secondary onClick={generateVisual} disabled={generate.pending}>
              <Sparkles size={17} /> {generate.pending ? 'Creating…' : 'Create a visual'}
            </Action>
          </div>
          <ActionFeedback action={generate} />
          {!!recipeConcepts?.length && <GeneratedGallery images={recipeConcepts} emptyText="" />}
        </section>
      </div>
    </Modal>
  );
}

export function RecipesPage() {
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState('');
  const [diet, setDiet] = useState('');
  const [cuisine, setCuisine] = useState('');
  const recipeId = params.get('recipe');
  const [view, setView] = useState<'discover' | 'history'>('discover');
  const rescue = ['true', '1'].includes(params.get('rescue') || '');
  const recipes = useData<Recipe[]>(
    `/recipes?q=${encodeURIComponent(query)}&diet=${encodeURIComponent(diet)}&rescue=${rescue}`,
  );
  const history = useData<CookRecord[]>('/recipes/history');
  const selectedRecipe = useData<Recipe>(recipeId ? `/recipes/${encodeURIComponent(recipeId)}` : null);
  const cuisines = [...new Set(recipes.data?.map((recipe) => recipe.cuisine))];
  const visible = recipes.data?.filter((recipe) => !cuisine || recipe.cuisine === cuisine);
  function openRecipe(id?: number) {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (id) next.set('recipe', String(id));
      else next.delete('recipe');
      return next;
    });
  }

  function setRescue(value: boolean) {
    setCuisine('');
    setView('discover');
    setParams(value ? { rescue: 'true' } : {});
  }

  return (
    <div className="feature-page">
      <FeatureHeader
        title="Recipe Studio"
        description="Cook with what you already have, from quick favorites to new ideas."
        actions={
          <Action
            secondary={view !== 'history'}
            onClick={() => setView((current) => (current === 'history' ? 'discover' : 'history'))}
          >
            <CalendarDays size={17} /> {view === 'history' ? 'Back to recipes' : 'Cooking history'}
          </Action>
        }
      />
      {view === 'history' ? (
        <Panel>
          <PanelHeading title="Cooking history" description="Recipes you confirmed cooking." />
          <QueryState loading={history.isLoading} error={history.error}>
            {!history.data?.length ? (
              <Blank
                title="No cooking history yet"
                description="Open a recipe and mark it as cooked to record it."
                icon={<CookingPot size={24} />}
              />
            ) : (
              history.data.map((record) => (
                <div className="feature-item-row" key={record.id}>
                  <div className="feature-row-icon">
                    <Utensils size={19} />
                  </div>
                  <div>
                    <strong>
                      {record.recipe_name ||
                        record.name ||
                        (typeof record.recipe === 'string' ? record.recipe : record.recipe?.name) ||
                        'Cooked recipe'}
                    </strong>
                    <small>{calendarDate(record.cooked_at || record.created_at)}</small>
                  </div>
                  <Tag tone="success">Cooked</Tag>
                </div>
              ))
            )}
          </QueryState>
        </Panel>
      ) : (
        <>
          <div className="feature-recipe-banner">
            <div className="feature-recipe-banner-icon">
              <Leaf size={29} />
            </div>
            <div>
              <h2>Rescue My Food</h2>
              <p>Find recipes that use products approaching their tracked date.</p>
            </div>
            <Action secondary={!rescue} onClick={() => setRescue(!rescue)}>
              {rescue ? 'Show all recipes' : 'Prioritize use-soon food'}
            </Action>
          </div>
          <Panel className="feature-filter-panel">
            <div className="feature-filter-row">
              <Field label="Search recipes">
                <span className="feature-search">
                  <Search size={17} />
                  <input
                    type="search"
                    placeholder="Search recipes or ingredients"
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                  />
                </span>
              </Field>
              <Select
                label="Diet"
                value={diet}
                onChange={setDiet}
                options={[
                  { value: '', label: 'All dietary options' },
                  ...['vegetarian', 'vegan', 'gluten-free', 'omnivore'].map((value) => ({
                    value,
                    label: titleCase(value),
                  })),
                ]}
              />
              <Select
                label="Cuisine"
                value={cuisine}
                onChange={setCuisine}
                options={[
                  { value: '', label: 'All cuisines' },
                  ...cuisines.map((value) => ({ value, label: value })),
                ]}
              />
            </div>
          </Panel>
          <QueryState loading={recipes.isLoading} error={recipes.error}>
            {visible?.length ? (
              <div className="feature-tile-grid">
                {visible.map((recipe) => (
                  <RecipeCard key={recipe.id} recipe={recipe} onOpen={() => openRecipe(recipe.id)} />
                ))}
              </div>
            ) : (
              <Panel>
                <Blank
                  title="No matching recipes"
                  description="Try a different search or dietary filter."
                  icon={<ChefHat size={25} />}
                />
              </Panel>
            )}
          </QueryState>
        </>
      )}
      {recipeId &&
        (selectedRecipe.data ? (
          <RecipeDetail key={recipeId} recipe={selectedRecipe.data} onClose={() => openRecipe()} />
        ) : (
          <Modal title="Recipe details" onClose={() => openRecipe()}>
            <QueryState loading={selectedRecipe.isLoading} error={selectedRecipe.error} />
          </Modal>
        ))}
    </div>
  );
}

type UsageSummary = { window_days: number; most_used: UsageRow[]; least_used: UsageRow[] };
type UsageRow = {
  name: string;
  unit: string;
  usage_events: number;
  estimated_daily_use: number;
  depletion_date?: string | null;
};

function UsageList({ title, rows, window }: { title: string; rows: UsageRow[]; window: number }) {
  return (
    <Panel>
      <PanelHeading
        title={title}
        description={`Based on consumption recorded in the past ${window} days.`}
      />
      {rows.length ? (
        rows.map((item, index) => (
          <div className="feature-item-row" key={`${item.name}-${item.unit}-${index}`}>
            <div>
              <strong>{item.name}</strong>
              <small>
                {quantity(item.estimated_daily_use)} {item.unit}/day
                {item.depletion_date && ` · Est. depletion ${calendarDate(item.depletion_date)}`}
              </small>
            </div>
            <Tag>
              {item.usage_events} {item.usage_events === 1 ? 'use' : 'uses'}
            </Tag>
          </div>
        ))
      ) : (
        <Blank
          title="No recorded products yet"
          description="Add stock and record consumption to show your usage patterns."
        />
      )}
    </Panel>
  );
}

type Restock = {
  id: number;
  name: string;
  unit: string;
  current_quantity: number | null;
  remaining_quantity: number | null;
  quantity: number;
  reason: string;
  depletion_date?: string;
  estimated_daily_use?: number;
  product_id?: number;
};
type ListingChoice = {
  id: number;
  vendor_name: string;
  price: number;
  stock: number;
  available: boolean;
  unit: string;
  tags: string[];
};
type ProductChoice = { id: number; name: string; unit: string; listings: ListingChoice[] };

function RestockEditor({ item, onClose }: { item?: Restock; onClose: () => void }) {
  const [name, setName] = useState(item?.name ?? '');
  const [unit, setUnit] = useState(item?.unit ?? 'pcs');
  const [amount, setAmount] = useState(item?.quantity ?? 1);
  const action = useAction();
  async function submit(event: FormEvent) {
    event.preventDefault();
    const result = await action.run(() =>
      api(item ? `/restock/${item.id}` : '/restock', {
        method: item ? 'PATCH' : 'POST',
        body: item ? { quantity: amount } : { name, quantity: amount, unit },
      }),
    );
    if (result) onClose();
  }

  return (
    <Modal title={item ? `Edit ${item.name}` : 'Add a restock item'} onClose={onClose}>
      <form className="feature-form" onSubmit={submit}>
        {!item && (
          <Field label="Product name">
            <input
              required
              maxLength={120}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>
        )}
        <Field label="Purchase quantity">
          <input
            required
            type="number"
            min="0.01"
            step="any"
            value={amount}
            onChange={(event) => setAmount(Number(event.target.value))}
          />
        </Field>
        {!item && (
          <Field label="Unit">
            <input
              required
              maxLength={30}
              value={unit}
              onChange={(event) => setUnit(event.target.value)}
            />
          </Field>
        )}
        {item && <Feedback tone="info">Quantity is measured in {item.unit}.</Feedback>}
        <ActionFeedback action={action} />
        <div className="feature-modal-actions">
          <Action secondary onClick={onClose}>
            Cancel
          </Action>
          <Action type="submit" disabled={action.pending}>
            <Check size={17} /> Save item
          </Action>
        </div>
      </form>
    </Modal>
  );
}

function RestockPurchase({ item, onClose }: { item: Restock; onClose: () => void }) {
  const [choice, setChoice] = useState('');
  const [amount, setAmount] = useState(1);
  const action = useAction();
  const search = useData<{ items: ProductChoice[] }>(`/marketplace?q=${encodeURIComponent(item.name)}`);
  const productId =
    search.data?.items.find((entry) => entry.name.toLowerCase() === item.name.toLowerCase())?.id ??
    search.data?.items[0]?.id;
  const detail = useData<ProductChoice>(productId ? `/marketplace/${productId}` : null);
  const options =
    detail.data?.listings.filter((listing) => listing.available && listing.stock > 0) ?? [];
  const selected = options.find((option) => String(option.id) === choice) ?? options[0];

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (selected)
      await action.run(
        () =>
          api('/cart/items', { method: 'POST', body: { listing_id: selected.id, quantity: amount } }),
        'Added to your cart.',
      );
  }

  return (
    <Modal
      title={`Shop for ${item.name}`}
      description={`Restock target is ${quantity(item.quantity)} ${item.unit}. Check the listing’s unit before adding packs.`}
      onClose={onClose}
    >
      <QueryState loading={detail.isLoading || search.isLoading} error={detail.error || search.error}>
        {!options.length ? (
          <Blank
            title="No available matching listings"
            description="Try similar products in the demonstration marketplace."
            icon={<ShoppingBasket size={24} />}
            action={
              <Link
                className="feature-button feature-secondary"
                to={`/marketplace?q=${encodeURIComponent(item.name)}`}
              >
                Browse marketplace
              </Link>
            }
          />
        ) : (
          <form className="feature-form" onSubmit={submit}>
            <Feedback tone="info">Demo listings use simulated prices and stock.</Feedback>
            <Select
              label="Vendor listing"
              value={String(selected?.id ?? '')}
              onChange={(value) => {
                setChoice(value);
                setAmount(1);
              }}
              options={options.map((option) => ({
                value: String(option.id),
                label: `${option.vendor_name} · ${currency(option.price)} per ${option.unit}`,
              }))}
            />
            <Field label="Number of packs">
              <input
                required
                min="1"
                max={selected?.stock}
                type="number"
                step="1"
                value={amount}
                onChange={(event) => setAmount(Number(event.target.value))}
              />
            </Field>
            <ActionFeedback action={action} />
            <div className="feature-modal-actions">
              <Link className="feature-button feature-secondary" to="/cart">
                View cart
              </Link>
              <Action type="submit" disabled={action.pending}>
                <ShoppingCart size={17} /> Add to cart
              </Action>
            </div>
          </form>
        )}
      </QueryState>
    </Modal>
  );
}

export function RestockPage() {
  const [editor, setEditor] = useState<Restock | 'new' | null>(null);
  const [purchase, setPurchase] = useState<Restock>();
  const action = useAction();
  const list = useData<Restock[]>('/restock');
  const usage = useData<UsageSummary>('/consumption/summary');
  const rows = list.data ?? [];

  return (
    <div className="feature-page">
      <FeatureHeader
        title="Restock List"
        description="See what’s running low, how quickly it’s used, and what to buy next."
        actions={
          <Action onClick={() => setEditor('new')}>
            <Plus size={17} /> Add item
          </Action>
        }
      />
      <div className="feature-metrics three">
        <div className="feature-stat">
          <Tag>
            <ClipboardList size={14} /> List items
          </Tag>
          <strong>{rows.length}</strong>
        </div>
        <div className="feature-stat">
          <Tag tone="warning">
            <Minus size={14} /> Out of stock
          </Tag>
          <strong>{rows.filter((item) => item.current_quantity === 0).length}</strong>
        </div>
        <div className="feature-stat">
          <Tag tone="info">
            <CalendarDays size={14} /> Depletion estimates
          </Tag>
          <strong>{rows.filter((item) => item.depletion_date).length}</strong>
        </div>
      </div>
      <Panel>
        <PanelHeading
          title="Your restock recommendations"
          description="Estimates use recorded stock and consumption. Each entry shows its reason."
          action={
            <Link to="/marketplace" className="feature-button feature-secondary">
              <ShoppingBasket size={17} /> Browse marketplace
            </Link>
          }
        />
        <ActionFeedback action={action} />
        <QueryState loading={list.isLoading} error={list.error}>
          {!rows.length ? (
            <Blank
              title="Your list is clear"
              description="Add an item, or let consumption records reveal what you use regularly."
              icon={<PackagePlus size={25} />}
            />
          ) : (
            <div className="feature-table-scroll">
              <table className="feature-table">
                <thead>
                  <tr>
                    <th>Product</th>
                    <th>Current</th>
                    <th>Est. remaining</th>
                    <th>Suggested purchase</th>
                    <th>Est. depletion</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <strong>{item.name}</strong>
                        <small>{item.reason}</small>
                      </td>
                      <td>
                        {item.current_quantity == null
                          ? '—'
                          : `${quantity(item.current_quantity)} ${item.unit}`}
                      </td>
                      <td>
                        {item.remaining_quantity == null
                          ? '—'
                          : `${quantity(item.remaining_quantity)} ${item.unit}`}
                      </td>
                      <td>
                        <strong>
                          {quantity(item.quantity)} {item.unit}
                        </strong>
                      </td>
                      <td>
                        {calendarDate(item.depletion_date)}
                        {item.estimated_daily_use ? (
                          <small>
                            {quantity(item.estimated_daily_use)} {item.unit}/day
                          </small>
                        ) : null}
                      </td>
                      <td>
                        <div className="feature-inline compact">
                          <Action secondary onClick={() => setPurchase(item)}>
                            <ShoppingCart size={15} /> Shop
                          </Action>
                          <Action secondary onClick={() => setEditor(item)}>
                            Edit
                          </Action>
                          <Action
                            secondary
                            iconOnly
                            label={`Remove ${item.name} from restock list`}
                            disabled={action.pending}
                            onClick={() =>
                              void action.run(
                                () => api(`/restock/${item.id}`, { method: 'DELETE' }),
                                'Removed from the list.',
                              )
                            }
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
      <QueryState loading={usage.isLoading} error={usage.error}>
        {usage.data && (
          <div className="feature-columns">
            <UsageList
              title="Most used products"
              rows={usage.data.most_used.filter((item) => item.usage_events > 0)}
              window={usage.data.window_days}
            />
            <UsageList
              title="Least used products"
              rows={usage.data.least_used}
              window={usage.data.window_days}
            />
          </div>
        )}
      </QueryState>
      {editor && (
        <RestockEditor item={editor === 'new' ? undefined : editor} onClose={() => setEditor(null)} />
      )}
      {purchase && <RestockPurchase item={purchase} onClose={() => setPurchase(undefined)} />}
    </div>
  );
}
