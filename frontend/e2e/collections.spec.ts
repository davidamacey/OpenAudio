import { analyze, expect, speechWav, succeeded, test, uniqueName } from './support';

test('collection: add recordings, align, play together and group speakers', async ({
  page,
  request,
  library,
}) => {
  const a = await library.upload(speechWav(), 'collection');
  const b = await library.upload(speechWav(), 'collection');
  // Grouping needs two voices to compare.
  for (const made of [a, b]) await analyze(request, made.id, ['diarization']);
  const name = uniqueName('set');
  library.named('collections', name);

  await page.goto('/collections');
  await page.getByRole('button', { name: 'New collection' }).first().click();
  const form = page.getByRole('dialog', { name: 'New collection' });
  await form.getByLabel('Name').fill(name);
  await form.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();

  await page.getByRole('button', { name: 'Add recordings' }).first().click();
  const add = page.getByRole('dialog', { name: 'Add recordings' });
  await add.getByLabel('Search recordings').fill('e2e collection');
  await add.getByRole('checkbox', { name: new RegExp(a.name) }).check();
  await add.getByRole('checkbox', { name: new RegExp(b.name) }).check();
  await add.getByRole('button', { name: 'Add 2' }).click();
  await expect(page.getByTestId('track')).toHaveCount(2);

  const align = page.getByRole('region', { name: 'Align' });
  await align.getByRole('button', { name: 'Align' }).click();
  await succeeded(align);
  await page.getByRole('button', { name: 'Play all tracks' }).click();
  await expect(page.getByRole('button', { name: 'Pause all tracks' })).toBeVisible();
  await page.getByRole('button', { name: 'Pause all tracks' }).click();

  const group = page.getByRole('region', { name: 'Group speakers' });
  await group.getByRole('button', { name: 'Group' }).click();
  await succeeded(group);

  await page.getByRole('button', { name: 'Delete the collection' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Delete' }).click();
  await expect(page).toHaveURL(/\/collections$/);
});
