import { expect, succeeded, test, toneWav, upload, remove } from './support';

test('library selection: batch clean, batch analyze, export and delete', async ({
  page,
  request,
}) => {
  const a = await upload(request, toneWav(6), 'batch');
  const b = await upload(request, toneWav(7), 'batch');
  await page.goto('/library');
  await page.getByLabel('Search recordings').fill('e2e batch');
  await page.getByRole('checkbox', { name: `Select ${a.name}` }).check();
  await page.getByRole('checkbox', { name: `Select ${b.name}` }).check();
  const bar = page.getByRole('group', { name: 'Selection actions' });

  await bar.getByRole('button', { name: 'Clean' }).click();
  let dialog = page.getByRole('dialog', { name: 'Clean 2 recordings' });
  await dialog.getByRole('button', { name: 'Clean', exact: true }).click();
  await succeeded(dialog);
  await dialog.getByRole('button', { name: 'Done' }).click();

  await bar.getByRole('button', { name: 'Analyze' }).click();
  dialog = page.getByRole('dialog', { name: 'Analyze 2 recordings' });
  await dialog.getByRole('checkbox', { name: /^Transcript/ }).uncheck();
  await dialog.getByRole('button', { name: 'Analyze', exact: true }).click();
  await succeeded(dialog);
  await dialog.getByRole('button', { name: 'Done' }).click();

  await bar.getByRole('button', { name: 'Export' }).click();
  dialog = page.getByRole('dialog', { name: 'Export 2 recordings' });
  await dialog.getByRole('radio', { name: 'JSON', exact: true }).click();
  await dialog.getByRole('button', { name: 'Export', exact: true }).click();
  await succeeded(dialog);
  await dialog.getByRole('button', { name: 'Close' }).last().click();

  await bar.getByRole('button', { name: 'Delete' }).click();
  const confirm = page.getByRole('dialog', { name: 'Delete 2 recordings?' });
  await confirm.getByRole('button', { name: 'Delete' }).click();
  await expect(page.getByRole('checkbox', { name: `Select ${a.name}` })).toHaveCount(0);
  await remove(request, a.id, b.id);
});
