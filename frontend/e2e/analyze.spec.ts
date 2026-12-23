import { expect, JOB_TIMEOUT, openRecording, test } from './support';

test('analyze fills the lanes, speakers and a clickable transcript', async ({ page, speech }) => {
  await openRecording(page, speech);
  await page.getByRole('button', { name: 'Analyze' }).click();
  await page.getByRole('menuitem', { name: /Full analysis/ }).click();

  await expect(page.getByTestId('label-row').first()).toBeVisible({ timeout: JOB_TIMEOUT });
  await expect(page.locator('[data-lane="speech"]')).toBeVisible({ timeout: JOB_TIMEOUT });
  await expect(page.locator('[data-lane^="speaker-"]').first()).toBeVisible();

  // Each step's results show as that step ends; transcription is the slowest, so wait for it here.
  await page.getByRole('tab', { name: /^Transcript/ }).click();
  const segment = page.getByTestId('segment').first();
  await expect(segment).toBeVisible({ timeout: JOB_TIMEOUT });
  const word = segment.locator('p button').nth(1);
  await word.click();
  await expect(page.getByRole('button', { name: 'Pause', exact: true })).toBeVisible();

  // Picking words picks the range, the way to mute or bleep them.
  await segment
    .locator('p button')
    .nth(3)
    .click({ modifiers: ['Shift'] });
  await expect(page.getByTestId('range')).toBeVisible();

  await page.getByRole('tab', { name: /^Speakers/ }).click();
  await expect(page.getByTestId('speaker').first()).toBeVisible();
});
