/** Safari's engine only: it moves an untouched slider to the middle when `max` changes. */
import { analyze, expect, test } from './support';

test('a library card starts with its playhead at the start', async ({ page, request, speech }) => {
  await analyze(request, speech.id, ['vad']);
  await page.goto('/library');
  const slider = page.getByRole('slider', { name: `Position in ${speech.name}` }).first();
  await expect.poll(async () => Number(await slider.getAttribute('max'))).toBeGreaterThan(0);
  await expect(slider).toHaveValue('0');
});
