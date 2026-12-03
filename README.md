# FridgeMind

**Your kitchen. Your rhythm. Smarter choices.**

FridgeMind is a local-first smart kitchen workspace. Save and compare fridge photos, manage dated inventory, cook with ingredients you have, forecast restocking, compare demonstration vendors, and visualize household shopping, consumption, and waste.

## Start with Docker Compose

Use Docker Desktop or Docker Engine with the Compose plugin. Run these commands from the project root.

```bash
[ -f .env ] || cp .env.example .env
docker compose up --build -d --wait
docker compose ps
```

Open [FridgeMind](http://localhost:8080). Compose starts PostgreSQL, applies the Alembic migration, seeds the reference catalog and demo data, and serves the React app through Nginx. PostgreSQL and photo storage use persistent volumes. To stop the services while keeping those volumes, run `docker compose down`.

The full FridgeMind bundle includes all three checkpoints under `models/`. Docker enables food detection, container detection, and YOLO instance masks by default. Rebuild the API service after changing weights.

For an earlier installation, set `INSTALL_VISION=1` in your existing `.env` and use the updated project files. The command below restores the two standard YOLO checkpoints if needed. The `fridgemind-containers.pt` checkpoint is supplied in the full FridgeMind bundle.

```bash
./scripts/install-models.sh
docker compose up --build -d --wait
```

Set `INSTALL_VISION=0` in `.env` and rebuild for a smaller image with Tesseract OCR, manual product entry, and OpenCV GrabCut masks.

## Demo accounts

| Workspace | Email | Password |
| --- | --- | --- |
| Household | `demo@fridgemind.local` | `FridgeMindDemo!` |
| Vendor | `vendor@fridgemind.local` | `FridgeMindDemo!` |

Use the buttons on the sign-in page to open either workspace. The household starts with 15 tracked products, dated inventory, previous scans, cooking and consumption records, restock suggestions, and simulated orders. **Settings → Demo data → Reset demo data** restores the demonstration household and its media. New accounts have independent household records. Vendor registrations can manage independent listings and assigned simulated orders. Set `SEED_DEMO_DATA=0` in a fresh deployment to skip demo accounts while retaining the reference recipe and category catalog.

## Develop locally

Prerequisites are Python 3.12, Node.js 22 or later, npm, and PostgreSQL 17. Use the Docker service for PostgreSQL or adapt `DATABASE_URL` for an existing local server. Install Tesseract 5 with English data for printed-date OCR. On macOS, `brew install tesseract` supplies the command. On Debian or Ubuntu, install `tesseract-ocr` and `tesseract-ocr-eng`.

```bash
cp .env.example .env
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-test.txt
npm --prefix frontend ci
docker compose up -d --wait db
```

Apply the database migrations and seed the demonstration environment.

```bash
cd backend
alembic upgrade head
alembic check
python -m app.seed
cd ..
```

Start the API in one terminal.

```bash
source .venv/bin/activate
cd backend
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Start the frontend in another terminal.

```bash
npm --prefix frontend run dev -- --host 127.0.0.1
```

Open [the development app](http://127.0.0.1:5173). Vite proxies `/api` to port 8000 and serves the application on the same origin as its session cookie. [FastAPI OpenAPI documentation](http://127.0.0.1:8000/docs) is available directly. Override the Vite API address with `FRIDGE_API_TARGET` when needed. Browser camera preview requires HTTPS or loopback access. The camera file picker and image upload remain available when browser preview is blocked.

### SQLite development fallback

When PostgreSQL is unavailable, omit the `DATABASE_URL` line from `.env`, and skip `docker compose up -d --wait db`. Restart the setup at `alembic upgrade head`. SQLite stores data at `data/fridgemind.db` by default. PostgreSQL is the primary Compose configuration and the recommended database when using multiple application processes.

### Pretrained computer vision and OCR

Run these commands from the root with the virtual environment activated.

```bash
python -m pip install -r backend/requirements-vision.txt
./scripts/install-models.sh
```

Restart the API. The example environment uses YOLO11n for detection and YOLO11n-seg for instance masks. Configure `SAM_WEIGHTS` with a supported local SAM 2 checkpoint to use prompted pretrained segmentation. Custom YOLO weights can be set with `YOLO_DETECT_WEIGHTS` and `YOLO_SEG_WEIGHTS`. Set `YOLO_FOOD_CLASSES` to a comma-separated list for compatible custom labels. Model paths can be absolute or relative to the project root. CPU is the default inference device.

Default COCO weights recognize classes such as apples, bananas, oranges, carrots, and broccoli. Packaged groceries such as milk, eggs, cheese, and yogurt can be entered manually, or detected with custom weights trained for those classes. Choose a photo and select **Upload photo** to start detection automatically. Review the suggested products before saving them to inventory. Add any missed item by name, or mark its region in the original photo if you want an OpenCV GrabCut mask. Stored demo scans use curated sample observations on a synthetic demonstration photograph.

Tesseract is the default OCR provider. To use EasyOCR, install `easyocr`, set `OCR_PROVIDER=easyocr`, and install its model weights or explicitly enable its model download with `EASYOCR_DOWNLOAD=1`. The freshness screen exposes date candidates for review. It keeps printed, user-entered, and estimated dates distinct. A refrigerator photo cannot establish food safety or the exact stock inside opaque containers.

See the [YOLO11 model documentation](https://docs.ultralytics.com/models/yolo11) and [SAM 2 documentation](https://docs.ultralytics.com/models/sam-2) for upstream checkpoints and licensing. Review the Ultralytics licensing terms before redistributing models or deploying a commercial derivative.

### Household container detector

FridgeMind runs a second local YOLO11n detector for steel dabbas, steel bowls, covered pots, glass jars, reusable plastic containers, milk pouches, egg trays, and bottles. The base detector adds generic kitchen items such as bowls, cups, and utensils when it recognizes them. The custom model also checks overlapping regions of larger photos to find small containers. Pouch predictions appear as packaged items so the packaging does not imply what is inside. OpenCV can create an outline mask for a container proposal. The detector finds the visible vessel. A scan can record the vessel and its location, or you can name its contents to add those contents to inventory.

The app looks for `models/fridgemind-containers.pt` locally. Set `FRIDGE_CONTAINER_WEIGHTS` to use another compatible checkpoint, or adjust `FRIDGE_CONTAINER_CONFIDENCE` to trade recall against false positives. Include the checkpoint in `models/` before building Docker with `INSTALL_VISION=1`. The generic kitchen model remains available when the custom checkpoint is missing.

The custom detector was fine-tuned with generated scenes. The source bundle includes three keyed training sheets, a separate validation sheet, and an empty refrigerator backdrop in `scripts/training_assets/`. The built-in ImageGen prompts specified strict 4-by-2 sheets of isolated steel dabbas, steel bowls, covered pots, glass jars, plastic food boxes, milk pouches, egg trays, and bottles against magenta, plus an empty small household fridge. The dataset builder places the objects in fridge scenes and writes bounding boxes from their image positions. Uploaded household photos were excluded from training. The shipped checkpoint trained for 14 epochs on 320 generated scenes with 768 labeled objects. It reached 0.922 box mAP50–95 on 80 held-out generated scenes with 176 labels. This metric describes the generated dataset. Occluded, unfamiliar, or poorly lit objects can still be missed.

Rebuild the synthetic dataset and train from the project root. Install the vision dependencies and run `./scripts/install-models.sh` first.

```bash
python scripts/build-container-dataset.py \
  --train-sheet scripts/training_assets/train-a.webp \
  --train-sheet scripts/training_assets/train-b.webp \
  --train-sheet scripts/training_assets/train-c.webp \
  --val-sheet scripts/training_assets/validation.webp \
  --background scripts/training_assets/empty-fridge.jpg \
  --background backend/app/static/demo-fridge.jpg \
  --output work/container-training/dataset --train-count 320 --val-count 80 --size 448
PYTORCH_ENABLE_MPS_FALLBACK=1 python scripts/train-fridge-containers.py \
  --dataset work/container-training/dataset/data.yaml --weights models/yolo11n.pt \
  --output models/fridgemind-containers.pt --epochs 14 --imgsz 416 --batch 16 \
  --device mps --freeze 10 --metrics work/container-training/metrics.json
```

Use `--device cpu` on hosts without Metal. A representative, separately labeled set of real refrigerator images is needed to estimate field accuracy.

### Image generation

Recipe Studio and Space Optimizer can save illustrative concepts. The default engine renders a local diagram from the recipe or the selected shelf arrangement. For a compatible hosted image model, set `IMAGE_GENERATION_API_KEY`, `IMAGE_GENERATION_BASE_URL`, and `IMAGE_GENERATION_MODEL` in `.env`, then restart the API. The integration uses the configured provider’s image generation endpoint. Household-private scan images stay in local storage. With **Keep scan-linked concepts local** enabled, the associated prompts also stay local. Scan-linked requests use the local fallback when the provider is unavailable. A requested hosted recipe illustration sends the recipe and concept prompt text.

## Tests

Run the backend tests with the pretrained weights and Tesseract available to cover actual inference.

```bash
source .venv/bin/activate
python -m pip install -r backend/requirements-test.txt -r backend/requirements-vision.txt
./scripts/install-models.sh
export YOLO_DETECT_WEIGHTS=models/yolo11n.pt
export YOLO_SEG_WEIGHTS=models/yolo11n-seg.pt
(cd backend && python -m pytest -q)
```

Backend tests use isolated temporary databases. They exercise authentication and authorization, scan upload and validation, real YOLO and OCR inference, box-prompted masks, persistence and comparison, freshness, cooking and consumption, restock predictions, analytics, vendor controls, cart calculations, checkout, and reset/isolation. The two optional inference tests skip when their corresponding prerequisites are absent.

Run the TypeScript and Vite build and the desktop/mobile browser tests against a running seeded development instance.

```bash
npm --prefix frontend run build
cd frontend
npx playwright install chromium
npm run test:e2e
```

Set `PLAYWRIGHT_BROWSER_PATH` to an existing Chrome executable to reuse it, or set `FRIDGE_TEST_URL` to point at a different running instance. The browser tests create records in the demo household. Use a separate development database for automated tests if preserving demo edits matters. Check Compose syntax separately with `docker compose config --quiet`.

## How the data stays connected

- Customers have a household and refrigerator. Photos, masks, snapshots, generated media and orders require authorization. Passwords use Argon2 and sessions use server-side token digests and HttpOnly cookies. Set `SESSION_COOKIE_SECURE=1` when serving through HTTPS.
- Inventory changes produce transaction records. Cooking uses an explicit confirmation and idempotency key. Disappearing products in a scan are reported as visibility changes and inventory changes require review.
- Restocking uses transparent recorded consumption rates over a 28-day window, with a low-stock threshold when there is little usage history. Space Optimizer uses OpenCV shelf edges and the union of available item masks or labeled item bounds to estimate visible 2D occupancy. Unknown regions remain uncertain.
- Marketplace ranking uses 55% delivered price, 25% rating, and 20% delivery time after normalization. Equal scores favor more reviews. Listings, stock, fees, reviews, distance when present, order fulfillment, and payments are all simulated. Order totals and analytics preserve the stored INR currency. The currency preference is saved for the account and no foreign exchange rates are assumed.
- Data and user-uploaded media live under `data/` by default, or in the Compose database and media volumes. Avoid committing `.env`, model weights, or runtime data. Local storage is scoped to the server, and backups are the operator’s responsibility.

## Project layout

`frontend/` contains the React and TypeScript workspace, responsive navigation, product imagery, and Playwright tests. `backend/app/` contains FastAPI routes, SQLAlchemy models, recipe and stock services, OCR, image storage, inference, and commerce. `backend/alembic/` contains the database migration and `backend/tests/` contains API and inference coverage. `scripts/install-models.sh` downloads the official YOLO11 weights. Dashboard, demo fridge, product, and recipe imagery were generated as sample content.

## Bundled demo imagery

The built-in ImageGen tool produced the photorealistic assets packaged with the project. The prompts asked for overhead produce on charcoal-olive stone for `frontend/public/dashboard-hero.webp`, a front-facing white refrigerator with visible produce and glass shelves for `backend/app/static/demo-fridge.jpg`, and two precisely tiled grocery and recipe contact sheets for `frontend/public/market/*.webp`. The contact sheets covered produce, pantry staples, dairy, bakery items, household supplies, and plated Indian and international dishes. The FridgeMind icon, wordmark, and monochrome SVG are original project assets under `frontend/public/`.
