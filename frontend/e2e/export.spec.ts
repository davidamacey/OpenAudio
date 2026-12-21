import { analyze, download, expect, openRecording, succeeded, test } from './support';

test('export labels, a range of audio and a voice clip set from one dialog', async ({
  page,
  request,
  speech,
}) => {
  await analyze(request, speech.id, ['diarization', 'transcription']);
  await openRecording(page, speech);
  await page.getByRole('button', { name: 'Export', exact: true }).first().click();
  const dialog = page.getByRole('dialog', { name: /^Export/ });
  const run = dialog.getByRole('button', { name: /^Export/ });
  const file = () => dialog.getByTestId('job').locator('a[download]').first();

  for (const [format, expected] of [
    ['SRT', '-->'],
    ['RTTM', 'SPEAKER'],
  ]) {
    await dialog.getByRole('radio', { name: format, exact: true }).click();
    await run.click();
    await succeeded(dialog);
    await expect(file()).toContainText(new RegExp(format, 'i'));
    expect((await download(page, file())).toString()).toContain(expected);
  }

  await dialog.getByRole('radio', { name: /^Voice clip set/ }).check();
  await dialog.getByRole('combobox', { name: /^Speaker/ }).selectOption({ index: 1 });
  await run.click();
  await succeeded(dialog);
  await expect(file()).toContainText('.zip');
  // A ZIP starts with "PK".
  expect((await download(page, file())).subarray(0, 2).toString()).toBe('PK');

  await dialog.getByRole('radio', { name: /^Audio/ }).check();
  await dialog.getByRole('radio', { name: 'WAV', exact: true }).click();
  await run.click();
  await succeeded(dialog);
  await expect(file()).toContainText('.wav');
  expect((await download(page, file())).subarray(0, 4).toString()).toBe('RIFF');
  await dialog.getByRole('button', { name: 'Close' }).last().click();

  await page.goto('/exports');
  await expect(page.getByTestId('job').first()).toHaveAttribute('data-status', 'succeeded');
});
