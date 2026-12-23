import { expect, test, toneWav, unique, uniqueName } from './support';

test('upload a file, watch it become ready and open it', async ({ page, library }) => {
  const name = uniqueName('upload');
  library.named('recordings', name);
  await page.goto('/library');
  await page.getByRole('button', { name: 'Upload' }).first().click();
  const dialog = page.getByRole('dialog', { name: 'Add audio' });
  await dialog.getByLabel('Analyze after upload').uncheck();
  await dialog
    .locator('input[type="file"]')
    .setInputFiles({ name: `${name}.wav`, mimeType: 'audio/wav', buffer: unique(toneWav()) });
  await expect(dialog.getByText('Uploaded', { exact: true })).toBeVisible();
  await dialog.getByRole('link', { name: /^Open/ }).click();

  await expect(page.getByRole('heading', { level: 1, name: new RegExp(name) })).toBeVisible();
  await page.getByRole('button', { name: 'Play', exact: true }).first().click();
  await expect(page.getByRole('button', { name: 'Pause', exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Delete the recording' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Delete' }).click();
  await expect(page).toHaveURL(/\/library$/);
});

test('record from the microphone into the library', async ({ page, request, library }) => {
  const name = uniqueName('microphone');
  library.named('recordings', name);
  await page.goto('/library');
  await page.getByRole('button', { name: 'Record' }).first().click();
  const dialog = page.getByRole('dialog', { name: 'Record audio' });
  await dialog.getByRole('button', { name: 'Record' }).click();
  await expect(dialog.getByRole('timer')).toHaveText('0:02', { timeout: 10_000 });
  await dialog.getByRole('button', { name: 'Stop' }).click();
  await dialog.getByLabel('Name').fill(name);
  await dialog.getByRole('button', { name: 'Add to library' }).click();
  await expect(dialog).toBeHidden();

  await expect(page.getByRole('link', { name: new RegExp(name) }).first()).toBeVisible();
  const list = await (await request.get(`/api/v1/recordings?q=${encodeURIComponent(name)}`)).json();
  expect(list.items).toHaveLength(1);
});
