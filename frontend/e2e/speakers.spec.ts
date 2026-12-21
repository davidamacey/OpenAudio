import { analyze, expect, openRecording, test, uniqueName } from './support';

test('rename a speaker once and see it everywhere, then manage the person', async ({
  page,
  request,
  speech,
}) => {
  await analyze(request, speech.id, ['diarization', 'transcription']);
  await openRecording(page, speech, 'speakers');
  const name = uniqueName('person');

  const speaker = page.getByTestId('speaker').first();
  await speaker.getByRole('textbox').fill(name);
  await speaker.getByRole('textbox').press('Enter');
  await expect(
    page.locator('[data-lane^="speaker-"]').filter({ hasText: name }).first()
  ).toBeVisible();

  await page.getByRole('tab', { name: /^Transcript/ }).click();
  await expect(page.getByRole('button', { name: `Rename ${name}` }).first()).toBeVisible();

  await page.getByRole('tab', { name: /^Speakers/ }).click();
  await speaker.getByRole('button', { name: 'New person' }).click();
  await expect(page.getByText(`${name} added to Speakers`).first()).toBeVisible();
  await speaker.getByRole('button', { name: 'Find matches' }).click();
  await expect(speaker.getByRole('list', { name: `Matches for ${name}` })).toBeVisible();

  await page.goto('/speakers');
  await page.getByLabel('Search people').fill(name);
  await page.getByRole('button', { name: `Details of ${name}` }).click();
  const drawer = page.getByRole('dialog', { name });
  await expect(drawer.getByRole('link', { name: speech.name })).toBeVisible();
  await drawer.getByLabel('I have checked that this is one person').check();
  await drawer.getByRole('button', { name: 'Delete person' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Delete' }).click();
  await expect(page.getByTestId('person')).toHaveCount(0);
});
