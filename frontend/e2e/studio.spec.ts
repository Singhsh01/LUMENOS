import { expect, test, type Page } from '@playwright/test';

test.describe.configure({ mode: 'serial' });
let page: Page;
const problems: string[] = [];
// Set SHOTS=1 to refresh docs/screenshots while the tests run.
const shot = async (name: string, full = false) => { if (process.env.SHOTS) { await page.waitForTimeout(500); await page.screenshot({ path: `../docs/screenshots/${name}.png`, fullPage: full }); } };

test.beforeAll(async ({ browser }) => {
  page = await browser.newPage({ baseURL: 'http://localhost:3199', viewport: { width: 1440, height: 900 } });
  page.on('pageerror', (e) => problems.push(String(e)));
  page.on('console', (m) => m.type() === 'error' && !m.text().includes('401') && problems.push(m.text()));
});
test.afterAll(async () => { expect(problems).toEqual([]); await page.close(); });

test('front page shows the live crystal', async () => {
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('The operating system for creative intelligence');
  await expect(page.locator('canvas')).toBeVisible();
  await expect(page.locator('canvas').locator('..')).toHaveClass(/opacity-100/, { timeout: 15_000 });
  await page.waitForTimeout(1500);
  await page.mouse.click(700, 330); // send a packet of light; it must not break anything
  await page.waitForTimeout(1000);
  await page.locator('canvas').evaluate((c) => (c as unknown as { crystal: { freeze(age: number): void } }).crystal.freeze(0.2));
  await shot('home');
});

test('signed-out visitors are sent to sign in, then create an account', async () => {
  await page.goto('/studio');
  await page.waitForURL('**/login');
  await page.getByRole('button', { name: 'Create an account' }).click();
  await page.getByLabel('Name').fill('Mira Sol');
  await page.getByLabel('Email').fill(`mira-${Date.now()}@example.com`);
  await page.getByLabel('Password').fill('a long enough password');
  await page.getByRole('button', { name: 'Create account', exact: true }).click();
  await page.waitForURL('**/studio');
  await expect(page.getByRole('heading', { name: 'Start with a project' })).toBeVisible();
  await page.waitForTimeout(1500);
  await shot('first-project');
  await page.getByRole('button', { name: 'Open the example project' }).click();
  await expect(page.getByText('Nothing made yet')).toBeVisible();
  await page.waitForTimeout(1500);
  await shot('studio-empty');
});

test('context is assembled, explained and shown before anything is sent', async () => {
  await page.getByLabel('What should it show?').fill('Mira beside the car, soft rain on the glass roof');
  await expect(page.getByText('8 of 10 items')).toBeVisible();
  await expect(page.getByText('1 conflict found')).toBeVisible();
  await page.getByRole('button', { name: /Read what will be sent/ }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('Your prompt wins')).toBeVisible();
  await expect(dialog.getByText('Harbour terrace')).toBeVisible();
  await shot('context-package');
  await dialog.getByRole('button', { name: 'Close' }).click();
});

test('a paired run is generated, labelled and inspectable', async () => {
  await page.getByLabel('Also run the bare prompt').check();
  await page.getByRole('button', { name: 'Generate both' }).click();
  await expect(page.getByRole('heading', { name: 'Bare prompt' })).toBeVisible();
  await expect(page.getByText('Test fixture', { exact: true })).toHaveCount(2, { timeout: 20_000 });
  await shot('studio');
  await page.getByRole('button', { name: 'Inspect', exact: true }).last().click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('Drawn by code, not by an AI model')).toBeVisible();
  await dialog.getByRole('tab', { name: 'Lineage' }).click();
  await expect(dialog.locator('.react-flow__node')).toHaveCount(10);
  await expect(dialog.locator('.react-flow__edge')).toHaveCount(9);
  await shot('lineage');
  const download = page.waitForEvent('download');
  await dialog.getByRole('link', { name: 'Download image' }).click();
  expect((await download).suggestedFilename()).toMatch(/^lumenos-.*\.png$/);
  await dialog.getByRole('button', { name: 'Close' }).click();
});

test('feedback becomes memory only after approval', async () => {
  await page.getByRole('button', { name: 'No', exact: true }).last().click();
  await page.getByLabel('Note').fill('too many lines');
  await page.getByRole('button', { name: 'Save' }).click();
  await page.getByRole('link', { name: 'Review it' }).click();
  const box = page.locator('input[value="Avoid: too many lines."]');
  await expect(box).toBeVisible();
  await shot('memory');
  await box.locator('xpath=ancestor::li').getByRole('button', { name: 'Approve' }).click();
  await expect(page.locator('p', { hasText: 'Avoid: too many lines.' })).toBeVisible();
  await page.getByRole('link', { name: 'Context', exact: true }).click();
  await expect(page.getByText('Learned')).toBeVisible();
});

test('context can be added, pinned and previewed', async () => {
  await page.getByRole('button', { name: 'Add an item' }).click();
  await page.getByLabel('Kind').selectOption('world');
  await page.getByLabel('Name', { exact: true }).fill('Night garage');
  await page.getByRole('textbox', { name: /^Text/ }).fill('A tiled garage lit by one lamp.');
  await page.getByRole('button', { name: 'Save' }).click();
  const row = page.locator('li', { hasText: 'Night garage' });
  await row.getByRole('button', { name: 'Pin' }).click();
  await expect(row.getByRole('button', { name: 'Always sent' })).toBeVisible();
  await page.evaluate(() => scrollTo(0, 0));
  await shot('context');
  await page.getByLabel('Prompt').fill('The car at the harbour');
  await page.getByRole('button', { name: 'Assemble' }).click();
  await expect(page.getByText('pinned by you').first()).toBeVisible();
});

test('revision keeps its parent', async () => {
  await page.getByRole('link', { name: 'Studio', exact: true }).click();
  await page.getByRole('button', { name: 'Revise' }).last().click();
  await page.getByLabel('What should it show?').fill('Mira beside the car, wide framing');
  await page.getByLabel('Also run the bare prompt').uncheck();
  await page.getByRole('button', { name: 'Generate', exact: true }).click();
  await expect(page.getByText('Does it work?')).toHaveCount(1, { timeout: 20_000 });
  await page.getByRole('button', { name: 'Inspect', exact: true }).click();
  await page.getByRole('tab', { name: 'Lineage' }).click();
  await expect(page.getByText('revised as')).toBeVisible();
  await page.getByRole('dialog').getByRole('button', { name: 'Close' }).click();
});

test('library, models, usage and settings work', async () => {
  await page.getByRole('link', { name: 'Library' }).click();
  await expect(page.locator('main li')).toHaveCount(3);
  await page.getByLabel('Search').fill('framing');
  await expect(page.locator('main li')).toHaveCount(1);
  await page.getByLabel('Search').fill('');
  await shot('library');
  await page.getByRole('link', { name: 'Models' }).click();
  await expect(page.getByText('Price not verified')).toBeVisible();
  await shot('models');
  await page.getByRole('link', { name: 'Usage' }).click();
  await expect(page.getByRole('cell', { name: 'fixture-card' })).toBeVisible();
  await page.getByLabel(/Project budget/).fill('12');
  await page.getByRole('button', { name: 'Save limits' }).click();
  await expect(page.getByText('committed of $12.00')).toBeVisible();
  await shot('usage');
  await page.getByRole('link', { name: 'Settings' }).click();
  await page.getByLabel('Name').fill('agent');
  await page.getByRole('button', { name: 'Create token' }).click();
  await expect(page.locator('code', { hasText: /^lma_/ })).toBeVisible();
  await page.getByRole('button', { name: 'Revoke' }).click();
  await expect(page.getByText('Never used')).toHaveCount(0);
  await page.reload(); // the token must be gone from the page, and from the screenshot
  await expect(page.getByLabel('Name')).toBeVisible();
  await shot('settings');
});

test('nothing overflows on a phone', async () => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const path of ['', 'studio', 'context', 'memory', 'library', 'models', 'usage', 'settings']) {
    await page.goto(`/${path}`);
    await expect(page.locator('h1, h2').first()).toBeAttached();
    await page.waitForTimeout(400);
    expect(await page.evaluate(() => document.documentElement.scrollWidth), path).toBeLessThanOrEqual(390);
    if (['studio', 'library'].includes(path)) await shot(`${path}-phone`);
  }
});
