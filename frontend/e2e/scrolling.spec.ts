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

test('the new tabs and the search page fit a phone with one scrollbar', async ({
  page,
  request,
  speech,
}) => {
  await analyze(request, speech.id, ['diarization', 'voice']);
  const paths = [
    ...['measure', 'ask', 'find'].map((tab) => `/r/${speech.id}?tab=${tab}`),
    '/search',
    '/search?mode=clip',
  ];
  for (const width of [1440, 430]) {
    await page.setViewportSize({ width, height: 700 });
    for (const path of paths) {
      await page.goto(path);
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      await expect(page.getByRole('status', { name: 'Loading' })).toHaveCount(0);
      const scrolls = await page.getByRole('main').evaluate((main) =>
        [...main.querySelectorAll('*')]
          .filter((el) => /auto|scroll/.test(getComputedStyle(el).overflowY))
          .filter((el) => el.scrollHeight > el.clientHeight + 1)
          .map((el) => el.outerHTML.slice(0, 120))
      );
      expect.soft(scrolls, `${path} at ${width}px`).toEqual([]);
      const sideways = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      );
      expect.soft(sideways, `${path} at ${width}px`).toBeLessThanOrEqual(0);
    }
  }
});

test('an open dialog holds the page behind it still', async ({ page }) => {
  await page.goto('/library');
  await page.getByRole('button', { name: 'About OpenAudio' }).click();
  await expect(page.getByRole('dialog', { name: 'About OpenAudio' })).toBeVisible();
  expect(await page.evaluate(() => getComputedStyle(document.documentElement).overflow)).toBe(
    'hidden'
  );
});
