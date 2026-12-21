/** One scrollbar at a time: no scrolling box inside the page, and a dialog holds the page still. */
import { analyze, expect, test } from './support';

test('the workbench has no scrolling box inside the page', async ({ page, request, speech }) => {
  await analyze(request, speech.id, ['vad']);
  await page.setViewportSize({ width: 1440, height: 600 });
  await page.goto(`/r/${speech.id}?tab=labels`);
  await expect(page.getByRole('tabpanel')).toBeVisible();
  const nested = await page.getByRole('main').evaluate((main) =>
    [...main.querySelectorAll('*')]
      .filter((el) => /auto|scroll/.test(getComputedStyle(el).overflowY))
      .filter((el) => el.scrollHeight > el.clientHeight + 1)
      .map((el) => el.outerHTML.slice(0, 120))
  );
  expect(nested).toEqual([]);
});

test('an open dialog holds the page behind it still', async ({ page }) => {
  await page.goto('/library');
  await page.getByRole('button', { name: 'About OpenAudio' }).click();
  await expect(page.getByRole('dialog', { name: 'About OpenAudio' })).toBeVisible();
  expect(await page.evaluate(() => getComputedStyle(document.documentElement).overflow)).toBe(
    'hidden'
  );
});
