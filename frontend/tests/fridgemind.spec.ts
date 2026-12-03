import { expect, test, type Page } from '@playwright/test';
import { fileURLToPath } from 'node:url';

async function demo(page: Page, vendor = false) {
  await page.goto('/login');
  await page.getByRole('button', { name: vendor ? 'Vendor demo' : 'Household demo' }).click();
  await expect(
    page.getByRole('heading', { name: vendor ? /vendor dashboard/i : /welcome back/i }),
  ).toBeVisible();
}

const destinations = [
  ['/fridge', 'My Fridge'],
  ['/freshness', 'Freshness Tracker'],
  ['/recipes', 'Recipe Studio'],
  ['/marketplace', 'Grocery Marketplace'],
  ['/cart', 'Shopping Cart'],
  ['/restock', 'Restock List'],
  ['/space', 'Space Optimizer'],
  ['/insights', 'Consumption Insights'],
  ['/history', 'Scan History'],
  ['/settings', 'Settings'],
];

test('desktop household navigation loads every destination and all images', async ({ page }) => {
  const pageErrors: string[] = [];
  const assetErrors: string[] = [];
  page.on('pageerror', (error) => pageErrors.push(error.message));
  page.on('response', (response) => {
    if (response.request().resourceType() === 'image' && response.status() >= 400)
      assetErrors.push(response.url());
  });
  await demo(page);
  await expect(page.getByText('Tracked products')).toBeVisible();
  await expect(page.getByRole('img', { name: 'Latest refrigerator scan' })).toBeVisible();
  await page.getByRole('button', { name: /^Notifications/ }).click();
  await expect(page.getByText('Notifications', { exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  const navigation = page.getByRole('navigation', { name: 'Main navigation' });
  for (const [url, title] of destinations) {
    await navigation.locator(`a[href="${url}"]`).click();
    await expect(page.getByRole('heading', { level: 1, name: title })).toBeVisible();
    await expect(page.getByRole('alert')).toHaveCount(0);
  }
  await expect(page.getByRole('heading', { name: 'Model availability' })).toBeVisible();
  expect(pageErrors).toEqual([]);
  expect(assetErrors).toEqual([]);
});

test('marketplace search, vendor comparison and simulated checkout', async ({ page }) => {
  await demo(page);
  await page.goto('/marketplace');
  await page.getByRole('searchbox', { name: 'Search groceries' }).fill('apple');
  await page.getByRole('link', { name: 'Compare vendors', exact: true }).first().click();
  await expect(page.getByRole('heading', { name: 'Compare vendors' })).toBeVisible();
  await expect(page.getByText('Best Value', { exact: true }).first()).toBeVisible();
  await page.getByRole('button', { name: 'Add to cart' }).first().click();
  await expect(page.getByText(/added .* to your cart/i)).toBeVisible();
  await page
    .getByRole('navigation', { name: 'Main navigation' })
    .getByRole('link', { name: 'Shopping Cart' })
    .click();
  await page.getByRole('button', { name: 'Continue to delivery' }).click();
  await page.getByLabel('Delivery address').fill('12 Sample Lane, Bengaluru 560001');
  await page.getByRole('button', { name: 'Review payment' }).click();
  await page.getByRole('checkbox', { name: /ready to place/i }).check();
  await page.getByRole('button', { name: 'Place demo order' }).click();
  await expect(page.getByRole('heading', { name: /demo order #\d+ placed/i })).toBeVisible();
  await page.getByRole('button', { name: 'View order history' }).click();
  await expect(page.getByRole('heading', { name: 'Order history' })).toBeVisible();
});

test('real photo upload, analysis and overlay views', async ({ page }) => {
  await demo(page);
  await page.goto('/fridge?scan=1');
  const photo = fileURLToPath(new URL('../../backend/app/static/demo-fridge.jpg', import.meta.url));
  let releaseAnalysis = () => {};
  const allowAnalysis = new Promise<void>((resolve) => {
    releaseAnalysis = resolve;
  });
  await page.route('**/api/scans/*/analyze', async (route) => {
    await allowAnalysis;
    await route.continue();
  });
  await page.locator('input[type="file"]').first().setInputFiles(photo);
  const analysisRequest = page.waitForResponse((response) =>
    /\/api\/scans\/\d+\/analyze$/.test(response.url()),
  );
  try {
    await page.getByRole('button', { name: 'Upload photo' }).click();
    await expect(page.getByRole('heading', { name: 'Scan review' })).toBeVisible();
    await expect(page.getByText('Photo saved. Looking for products and containers…')).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Products to confirm' })).toBeHidden();
    await expect(page.getByRole('button', { name: 'Analyze image' })).toBeHidden();
  } finally {
    releaseAnalysis();
  }
  expect((await analysisRequest).ok()).toBeTruthy();
  await expect(page.getByRole('heading', { name: 'Products to confirm' })).toBeVisible();
  const statusResponse = await page.request.get('/api/vision/status');
  const status = await statusResponse.json();
  await page.getByRole('button', { name: 'Original', exact: true }).click();
  const detection = page.getByRole('button', { name: 'Detection', exact: true });
  const segmentation = page.getByRole('button', { name: 'Segmentation', exact: true });
  if (status.detection.available) {
    await expect(detection).toBeEnabled();
    await expect(segmentation).toBeEnabled();
    await detection.click();
    await segmentation.click();
    await expect(page.getByRole('button', { name: /view mask/i }).first()).toBeVisible();
  } else {
    await expect(page.getByText(/enter products manually/i).first()).toBeVisible();
  }
});

test('vendor workspace loads catalog and restricts household API access', async ({ page }) => {
  await demo(page, true);
  await expect(page.getByRole('heading', { name: 'Product catalog' })).toBeVisible();
  expect((await page.request.get('/api/dashboard')).status()).toBe(403);
  await page.goto('/fridge');
  await expect(page).toHaveURL(/\/vendor$/);
});

test('mobile layout uses bottom navigation and fits the viewport', async ({ browser }) => {
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
  });
  const page = await context.newPage();
  const base = process.env.FRIDGE_TEST_URL ?? 'http://127.0.0.1:5173';
  await page.goto(`${base}/login`);
  await page.getByRole('button', { name: 'Household demo' }).tap();
  await expect(page.getByRole('heading', { name: /welcome back/i })).toBeVisible();
  const nav = page.getByRole('navigation', { name: 'Mobile navigation' });
  await expect(nav).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await nav.getByRole('link', { name: 'Scan', exact: true }).tap();
  await expect(page.getByRole('heading', { name: 'Start a fridge scan' })).toBeVisible();
  await page.getByRole('button', { name: 'Take photo', exact: true }).tap();
  const camera = page.getByRole('dialog', { name: 'Take a fridge photo' });
  await expect(camera.getByRole('button', { name: 'Capture photo' })).toBeEnabled();
  await camera.getByRole('button', { name: 'Capture photo' }).tap();
  await expect(page.getByRole('img', { name: 'Photo preview before upload' })).toBeVisible();
  await nav.getByRole('button', { name: 'More' }).tap();
  await page.getByRole('dialog', { name: 'Navigation' }).getByRole('link', { name: 'Space Optimizer' }).tap();
  await expect(page.getByRole('heading', { level: 1, name: 'Space Optimizer' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await context.close();
});

test('scan comparison and a persisted space optimizer illustration', async ({ page }) => {
  await demo(page);
  await page.goto('/history');
  await page.getByRole('button', { name: 'Compare scans', exact: true }).click();
  await expect(page.getByText('Newly visible', { exact: true })).toBeVisible();
  await expect(page.getByText('Unchanged', { exact: true })).toBeVisible();
  await page.goto('/space');
  await page.getByLabel('Arrangement idea').fill('Group visible vegetables together on one shelf.');
  await page.getByRole('button', { name: 'Create visual concept' }).click();
  await expect(page.getByText('Illustrative kitchen concept saved.')).toBeVisible();
  await expect(page.getByText('Illustrative concept', { exact: true }).first()).toBeVisible();
  await page.reload();
  await expect(page.getByText('Illustrative concept', { exact: true }).first()).toBeVisible();
});
