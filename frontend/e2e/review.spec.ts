import { analyze, expect, labels, test } from './support';

// The review queue is shared with the whole library, so tests only touch their own labels.

test('accept an uncertain label from the review queue', async ({ page, request, speech }) => {
  await analyze(request, speech.id, ['vad']);
  await page.goto('/review');
  await page.getByRole('slider').fill('1');
  const own = page.getByTestId('review-row').filter({ hasText: speech.name });
  const more = page.getByRole('button', { name: 'Load more' });
  const rows = page.getByTestId('review-row');
  await expect(rows.first()).toBeVisible();
  // The queue holds the whole library's labels: page through it, one loaded page at a time.
  for (let i = 0; i < 100 && !(await own.count()) && (await more.isVisible()); i++) {
    const shown = await rows.count();
    await more.click();
    await expect.poll(() => rows.count()).toBeGreaterThan(shown);
  }
  await expect(own.first()).toBeVisible();
  const before = await own.count();
  await own.first().getByRole('button', { name: 'Accept', exact: true }).click();
  await expect(own).toHaveCount(before - 1);
});

test('search labels, then fix and delete them with the keyboard', async ({
  page,
  request,
  tone,
}) => {
  const marker = `e2e marker ${Date.now()}`;
  for (const at of [1, 2, 3]) {
    const res = await request.post(`/api/v1/recordings/${tone.id}/annotations`, {
      data: { layer: 'label', start_s: at, end_s: at + 0.5, label: `${marker} ${at}` },
    });
    expect(res.status()).toBe(201);
  }
  await page.goto('/review');
  await page.getByRole('radio', { name: 'Search labels' }).click();
  await page.getByLabel('Search all labels').fill(marker);
  const rows = page.getByTestId('review-row');
  await expect(rows).toHaveCount(3);

  await page.getByRole('heading', { level: 1 }).click();
  await page.keyboard.press('Space');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('f');
  const field = page.getByLabel('Corrected text');
  await field.fill(`${marker} corrected`);
  await field.press('Enter');
  await expect(rows.nth(1)).toContainText(`${marker} corrected`);
  await page.getByRole('heading', { level: 1 }).click();
  await page.keyboard.press('Delete');
  await expect(rows).toHaveCount(2);
  await expect.poll(async () => (await labels(request, tone.id)).length).toBe(2);
});
