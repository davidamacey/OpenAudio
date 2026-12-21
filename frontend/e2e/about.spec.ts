import { expect, test } from './support';

test('the logo opens About, with how it works and the models in use', async ({ page }) => {
  await page.goto('/library');
  await page.getByRole('button', { name: 'About OpenAudio' }).click();
  const dialog = page.getByRole('dialog', { name: 'About OpenAudio' });
  await expect(dialog.getByRole('heading', { name: 'How it works' })).toBeVisible();
  await expect(dialog.getByText('Who spoke when')).toBeVisible();
  await expect(dialog.getByText('speaker-diarization-community-1')).toBeVisible();
  // Two models do this job; it is still named once.
  await expect(dialog.getByText('Words and timestamps')).toHaveCount(1);
  await expect(dialog.getByText('Extracting a sound')).toHaveCount(1);
  await dialog.getByRole('button', { name: 'Close' }).click();
  await expect(dialog).toBeHidden();
});
