import { dragRange, expect, openRecording, succeeded, test } from './support';

test('mute a range, trim silence and split at pauses, each into a new copy', async ({
  page,
  speech,
}) => {
  await openRecording(page, speech, 'edit');
  await dragRange(page, 0.1, 0.2);
  const panel = page.getByRole('tabpanel');

  const redact = panel.getByRole('region', { name: 'Mute or bleep' });
  await redact.getByRole('radio', { name: 'Bleep' }).click();
  await redact.getByRole('button', { name: /^Bleep 1 range/ }).click();
  await succeeded(redact);
  await expect(redact.getByTestId('result')).toHaveCount(1);

  const trim = panel.getByRole('region', { name: 'Trim silence' });
  await trim.getByRole('button', { name: 'Trim silence' }).click();
  await succeeded(trim);
  await expect(trim.getByTestId('result')).toHaveCount(1);

  const split = panel.getByRole('region', { name: 'Split at pauses' });
  await split.getByRole('button', { name: 'Split into parts' }).click();
  await succeeded(split);
  await expect(split.getByTestId('result').first()).toBeVisible();
});
