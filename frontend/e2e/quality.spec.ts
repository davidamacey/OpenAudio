import { expect, JOB_TIMEOUT, openRecording, succeeded, test } from './support';

test('quality: cleaning shows the scores before and after', async ({ page, speech }) => {
  await openRecording(page, speech, 'clean');
  const panel = page.getByRole('tabpanel');
  await panel.getByRole('button', { name: 'Clean', exact: true }).click();
  await succeeded(panel);

  const quality = panel.getByTestId('quality');
  const speechRow = quality.getByRole('row').filter({ hasText: 'Speech (1 to 5)' });
  // Before, after and the change.
  await expect(speechRow).toContainText(/\d\.\d\s*\d\.\d\s*[+-]\d\.\d/, { timeout: JOB_TIMEOUT });
  await expect(quality.getByRole('row').filter({ hasText: 'Usefulness' })).toContainText(/\d\.\d/);
  await page.screenshot({ path: 'e2e/.artifacts/screenshots/quality.png', fullPage: true });

  await page.goto('/library');
  await page.getByRole('searchbox', { name: 'Search recordings' }).fill(speech.name);
  await expect(page.getByTitle('Speech quality, from 1 to 5').first()).toBeVisible();
});
