import { expect, test, type Page } from '@playwright/test';

async function household(page: Page) {
  const email = `workflow-${Date.now()}-${Math.random().toString(36).slice(2, 9)}@example.org`;
  const response = await page.request.post('/api/auth/register', {
    data: { email, name: 'Workflow Tester', password: 'WorkflowTest#2026', role: 'customer' },
  });
  expect(response.status()).toBe(201);
}

async function fixturePhoto(page: Page, filename: string, drawFruit: boolean) {
  const content = await page.evaluate((fruit) => {
    const canvas = document.createElement('canvas');
    canvas.width = 480;
    canvas.height = 320;
    const context = canvas.getContext('2d')!;
    context.fillStyle = '#e7e9e2';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.fillStyle = '#aeb5aa';
    context.fillRect(0, 290, canvas.width, 5);
    if (fruit) {
      context.beginPath();
      context.ellipse(240, 160, 94, 67, 0, 0, Math.PI * 2);
      context.fillStyle = '#b84132';
      context.fill();
      context.beginPath();
      context.ellipse(218, 144, 21, 12, 0, 0, Math.PI * 2);
      context.fillStyle = '#e4a58a';
      context.fill();
    }
    return canvas.toDataURL('image/png').split(',')[1];
  }, drawFruit);
  await page
    .locator('input[type="file"]')
    .first()
    .setInputFiles({ name: filename, mimeType: 'image/png', buffer: Buffer.from(content, 'base64') });
  await page.getByRole('button', { name: 'Upload photo' }).click();
  await expect(page.getByRole('heading', { name: 'Scan review' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Products to confirm' })).toBeVisible();
}

test('a saved scan can retry a failed automatic analysis without uploading another photo', async ({
  page,
}) => {
  await household(page);
  await page.goto('/fridge');
  await page.route('**/api/scans/*/analyze', (route) =>
    route.fulfill({ status: 503, json: { detail: 'Temporary analysis error.' } }),
  );
  await fixturePhoto(page, 'retry.png', false);
  await expect(page.getByRole('img', { name: 'Original refrigerator scan' })).toBeVisible();
  await expect(page.getByText(/Photo saved\. Automatic analysis could not finish/)).toBeVisible();
  await expect(page.getByText('Optional mask tools', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Segment a selected region' })).toBeHidden();
  const [before] = await (await page.request.get('/api/scans')).json();
  expect(before.analyzed_at).toBeNull();

  await page.unroute('**/api/scans/*/analyze');
  const retry = page.waitForResponse((response) =>
    response.url().endsWith(`/api/scans/${before.id}/analyze`),
  );
  await page.getByRole('button', { name: 'Retry analysis' }).click();
  expect((await retry).ok()).toBeTruthy();
  await expect(page.getByText(/Photo saved\. Automatic analysis could not finish/)).toBeHidden();
  const after = await (await page.request.get('/api/scans')).json();
  expect(after).toHaveLength(1);
  expect(after[0]).toMatchObject({ id: before.id, status: 'analyzed' });
});

test('unnamed containers remain scan observations while named contents can enter inventory', async ({
  page,
}) => {
  await household(page);
  await page.goto('/fridge');

  const suggestions = ['steel dabba', 'glass jar', 'plastic container'].map((label, index) => ({
    id: index + 1,
    name: label,
    label,
    observation_type: 'container',
    confidence: 0.86,
    bbox: [0.1 + index * 0.2, 0.2, 0.28 + index * 0.2, 0.6],
    category: 'Storage container',
    location: 'Middle shelf',
    source: 'yolo-container',
    has_mask: false,
  }));
  await page.route('**/api/scans/*/analyze', async (route) => {
    const saved = await page.request.get(
      route
        .request()
        .url()
        .replace(/\/analyze$/, ''),
    );
    expect(saved.ok()).toBeTruthy();
    const scan = await saved.json();
    await route.fulfill({
      json: {
        ...scan,
        status: 'analyzed',
        analyzed_at: new Date().toISOString(),
        detection_url: scan.image_url,
        detections: suggestions,
      },
    });
  });
  await fixturePhoto(page, 'containers.png', false);
  await expect(page.getByRole('img', { name: 'Detection refrigerator scan' })).toBeVisible();
  await expect(page.getByText('Container · Steel dabba · 86%')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Save scan' })).toBeVisible();
  await expect(page.getByLabel('Contents of Glass jar (optional)')).toHaveValue('');
  await page.getByLabel('Contents of Steel dabba (optional)').fill('Leftover dal');
  await page.getByRole('button', { name: 'Dismiss Plastic container suggestion' }).click();
  await expect(page.getByLabel('Contents of Plastic container (optional)')).toBeHidden();

  await page.route('**/api/scans/*/confirm', async (route) => {
    const body = route.request().postDataJSON();
    expect(body.items).toHaveLength(1);
    expect(body.items[0]).toMatchObject({ name: 'Leftover dal', detection_id: 1 });
    expect(body.items[0]).not.toHaveProperty('confidence');
    expect(body.items[0]).not.toHaveProperty('containerLabel');
    expect(body.dismissed_container_ids).toEqual([3]);

    const saved = await page.request.get(
      route
        .request()
        .url()
        .replace(/\/confirm$/, ''),
    );
    const scan = await saved.json();
    await route.fulfill({
      json: {
        ...scan,
        status: 'confirmed',
        confirmed_at: new Date().toISOString(),
        detection_url: scan.image_url,
        detections: [{ ...suggestions[0], name: 'Leftover dal', inventory_id: 1 }, suggestions[1]],
      },
    });
  });
  await page.getByRole('button', { name: 'Confirm inventory' }).click();
  await expect(page.getByText('This scan has a saved inventory snapshot.')).toBeVisible();
  await expect(page.getByText('Container · Glass jar · 86%')).toBeVisible();
});

test('selected region creates a real mask and confirmed scans compare without deducting hidden stock', async ({
  page,
}) => {
  await household(page);
  await page.goto('/fridge');
  await fixturePhoto(page, 'selected-fruit.png', true);
  await page.getByText('Optional mask tools', { exact: true }).click();
  await page.getByRole('button', { name: 'Segment a selected region' }).click();
  const dialog = page.getByRole('dialog', { name: 'Segment an object region' });
  await dialog.getByLabel('Product name').fill('Fixture apple');
  await dialog.getByText('Enter region edges as percentages').click();
  await dialog.getByLabel('Left edge (%)').fill('20');
  await dialog.getByLabel('Top edge (%)').fill('20');
  await dialog.getByLabel('Right edge (%)').fill('80');
  await dialog.getByLabel('Bottom edge (%)').fill('80');
  await dialog.getByRole('button', { name: 'Create region mask' }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole('img', { name: 'Segmentation refrigerator scan' })).toBeVisible();
  await page.getByRole('button', { name: /Fixture apple.*View mask/ }).click();
  const mask = page.getByRole('dialog', { name: 'Fixture apple segmentation mask' });
  await expect(mask.getByRole('img', { name: 'Pixel mask for Fixture apple' })).toBeVisible();
  await mask.getByRole('button', { name: 'Close dialog' }).click();
  await page.getByRole('button', { name: 'Confirm inventory' }).click();
  await expect(page.getByText('This scan has a saved inventory snapshot.')).toBeVisible();

  await fixturePhoto(page, 'empty-view.png', false);
  await page.getByRole('button', { name: 'Save empty observation' }).click();
  await expect(page.getByText('This scan has a saved inventory snapshot.')).toBeVisible();
  await page.goto('/history');
  await page.getByRole('button', { name: 'Compare scans' }).click();
  await expect(page.getByText('No longer visible', { exact: true })).toBeVisible();
  await expect(page.getByText('Fixture apple', { exact: true })).toBeVisible();
  const inventory = await (await page.request.get('/api/inventory')).json();
  expect(inventory.find((entry: { name: string }) => entry.name === 'Fixture apple').quantity).toBe(1);
});

test('a packaging photo updates freshness only after the household confirms the OCR candidate', async ({
  page,
}) => {
  await household(page);
  const models = await (await page.request.get('/api/vision/status')).json();
  test.skip(!models.ocr.available, 'This installation has no active OCR engine.');
  await page.goto('/fridge');
  await page.getByRole('button', { name: 'Add product', exact: true }).click();
  const item = page.getByRole('dialog', { name: 'Add a product' });
  await item.getByLabel('Product name').fill('Fixture carton');
  await item.getByRole('button', { name: 'Save product' }).click();
  await expect(item).toBeHidden();

  await page.goto('/freshness');
  const content = await page.evaluate(() => {
    const canvas = document.createElement('canvas');
    canvas.width = 930;
    canvas.height = 210;
    const context = canvas.getContext('2d')!;
    context.fillStyle = '#fff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.fillStyle = '#000';
    context.font = '600 57px Arial';
    context.fillText('BEST BEFORE: 2027-04-25', 30, 129);
    return canvas.toDataURL('image/png').split(',')[1];
  });
  await page.locator('input[type="file"]').setInputFiles({
    name: 'printed-date.png',
    mimeType: 'image/png',
    buffer: Buffer.from(content, 'base64'),
  });
  await page.getByRole('button', { name: 'Read date' }).click();
  await page.getByLabel('Apply to product').selectOption({ label: 'Fixture carton' });
  await page.getByRole('button', { name: 'Review date' }).first().click();
  const editor = page.getByRole('dialog', { name: 'Edit product' });
  await expect(editor.getByLabel('Printed or known date')).toHaveValue('2027-04-25');
  const before = await (await page.request.get('/api/inventory')).json();
  expect(before[0].date_source).toBe('unknown');
  await editor.getByRole('button', { name: 'Confirm date and save' }).click();
  await expect(editor).toBeHidden();
  await expect(page.getByText(/OCR-confirmed printed date/)).toBeVisible();
  const after = await (await page.request.get('/api/inventory')).json();
  expect(after[0]).toMatchObject({
    date_source: 'printed',
    expiry_kind: 'best_before',
    recorded_expiry_date: '2027-04-25',
  });
});

test('cooking a matched recipe waits for confirmation and records the inventory deduction', async ({
  page,
}) => {
  await household(page);
  for (const item of [
    { name: 'Cucumber', quantity: 2, unit: 'pcs' },
    { name: 'Yogurt', quantity: 300, unit: 'g' },
    { name: 'Lemon', quantity: 2, unit: 'pcs' },
  ]) {
    const saved = await page.request.post('/api/inventory', { data: item });
    expect(saved.status()).toBe(201);
  }
  const recipes = await (await page.request.get('/api/recipes')).json();
  const recipe = recipes.find((entry: { name: string }) => entry.name === 'Cucumber Raita');
  expect(recipe.match_percent).toBe(100);
  await page.goto(`/recipes?recipe=${recipe.id}`);
  const recipeDialog = page.getByRole('dialog', { name: 'Cucumber Raita' });
  await recipeDialog.getByRole('button', { name: 'Mark as cooked' }).click();
  const before = await (await page.request.get('/api/inventory')).json();
  expect(before.find((entry: { name: string }) => entry.name === 'Yogurt').quantity).toBe(300);
  await recipeDialog.getByRole('button', { name: 'Confirm and deduct' }).click();
  await expect(recipeDialog.getByText('Cooking recorded. Available ingredients were updated.')).toBeVisible();
  const after = await (await page.request.get('/api/inventory')).json();
  expect(after.find((entry: { name: string }) => entry.name === 'Yogurt').quantity).toBe(100);
  const history = await (await page.request.get('/api/recipes/history')).json();
  expect(history).toHaveLength(1);
});
