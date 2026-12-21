import { download, dragRange, expect, openRecording, succeeded, test } from './support';

test('extract: pick a range, describe the sound, audition and keep both halves', async ({
  page,
  speech,
}) => {
  await openRecording(page, speech, 'extract');
  await dragRange(page, 0.2, 0.5);
  const panel = page.getByRole('tabpanel');
  await expect(panel.getByRole('radio', { name: /^Only/ })).toBeChecked();
  await panel.getByLabel('What should be pulled out?').fill('speech');
  await panel.getByRole('button', { name: 'Extract', exact: true }).click();
  await succeeded(panel);

  const results = panel.getByTestId('result');
  await expect(results).toHaveCount(2);
  const first = results.first();
  await expect(first.getByRole('button', { name: /^Play/ })).toBeEnabled();
  await first.getByRole('button', { name: /^Play/ }).click();
  await first.getByRole('textbox').fill(`${speech.name} pulled`);
  await first.getByRole('textbox').press('Tab');
  await expect(page.getByText('Name saved').first()).toBeVisible();
  const audio = await download(page, first.getByRole('link', { name: /^Download/ }));
  expect(audio.length).toBeGreaterThan(1000);
});
