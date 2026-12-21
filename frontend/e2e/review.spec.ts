import { analyze, expect, test } from './support';

test('review uncertain labels with the keyboard and search them', async ({
  page,
  request,
  speech,
}) => {
  await analyze(request, speech.id, ['diarization', 'transcription', 'events']);
  await page.goto('/review');
  await page.getByRole('slider').fill('1');
  const rows = page.getByTestId('review-row');
  await expect(rows.first()).toBeVisible();
  const count = await rows.count();

  await page.getByRole('heading', { level: 1 }).click();
  await page.keyboard.press('Space');
  await page.keyboard.press('a');
  await expect(rows).toHaveCount(count - 1);
  await page.keyboard.press('Delete');
  await expect(rows).toHaveCount(count - 2);
  await page.keyboard.press('f');
  const field = page.getByLabel('Corrected text');
  await field.fill('e2e corrected');
  await field.press('Enter');
  await expect(rows).toHaveCount(count - 3);

  await page.getByRole('radio', { name: 'Search labels' }).click();
  await page.getByLabel('Search all labels').fill('e2e corrected');
  await expect(rows.first()).toContainText('e2e corrected');
});
