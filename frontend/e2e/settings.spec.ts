import { expect, test } from './support';

test('save analysis defaults and see the models', async ({ page, request, library }) => {
  const before = await (await request.get('/api/v1/settings')).json();
  library.restore(() => request.put('/api/v1/settings', { data: before }));
  await page.goto('/settings');
  await page.getByLabel('Spoken language').selectOption('de');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText('Settings saved').first()).toBeVisible();
  await page.reload();
  await expect(page.getByLabel('Spoken language')).toHaveValue('de');

  await page.goto('/models');
  await expect(page.getByRole('article').first()).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Workers' })).toBeVisible();
});
