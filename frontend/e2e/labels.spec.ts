import { expect, labels, openRecording, test } from './support';

test('label by keyboard: add, edit, split, merge, bulk relabel, delete and undo', async ({
  page,
  request,
  tone,
}) => {
  await openRecording(page, tone);
  const panel = page.getByRole('tabpanel');
  const saved = panel.getByTestId('save-state');
  await expect(panel.getByText('No labels yet')).toBeVisible();

  // A range from the playhead with [ and ], then L.
  await page.getByRole('heading', { level: 1 }).click();
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('[');
  for (let i = 0; i < 3; i++) await page.keyboard.press('ArrowRight');
  await page.keyboard.press(']');
  await page.keyboard.press('l');
  const text = panel.getByLabel('Text', { exact: true });
  await expect(text).toBeFocused();
  await text.fill('first tone');
  await text.press('Enter');
  await expect(saved).toHaveText('All changes saved');
  await expect
    .poll(async () => (await labels(request, tone.id)).map((l) => l.label))
    .toEqual(['first tone']);

  await page.reload();
  await expect(panel.getByTestId('label-row')).toHaveCount(1);

  // Split at the playhead.
  await panel
    .getByTestId('label-row')
    .getByRole('button', { name: /first tone/ })
    .click();
  await page.getByRole('heading', { level: 1 }).click();
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('s');
  await expect(panel.getByTestId('label-row')).toHaveCount(2);
  await expect(saved).toHaveText('All changes saved');

  // Tick both and merge, then undo the merge.
  await panel.getByRole('checkbox', { name: /^Tick all/ }).check();
  await panel.getByRole('button', { name: 'Merge' }).click();
  await expect(panel.getByTestId('label-row')).toHaveCount(1);
  await panel.getByRole('button', { name: 'Undo' }).click();
  await expect(panel.getByTestId('label-row')).toHaveCount(2);

  // A class with a key, then a bulk relabel.
  const className = `e2e ${Date.now()}`;
  await panel.getByRole('button', { name: 'Classes' }).click();
  const dialog = page.getByRole('dialog', { name: 'Label classes' });
  await dialog.getByLabel('New class name').fill(className);
  await dialog.getByRole('button', { name: 'Add' }).click();
  await expect(dialog.getByLabel(`Name of ${className}`)).toBeVisible();
  await dialog.getByRole('button', { name: 'Close' }).click();
  await panel.getByRole('checkbox', { name: /^Tick all/ }).check();
  await panel.getByLabel('Set the class of the ticked labels').selectOption({ label: className });
  await expect(panel.getByTestId('label-row').first()).toContainText(className);
  await expect(panel.getByTestId('label-row').nth(1)).toContainText(className);

  // Drag a lane block's right edge to change its end.
  const before = (await labels(request, tone.id))[1].end_s;
  const block = page.locator('[data-lane="label"] button').nth(1);
  const box = (await block.boundingBox())!;
  await page.mouse.move(box.x + box.width - 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width + 60, box.y + box.height / 2, { steps: 5 });
  await page.mouse.up();
  await expect.poll(async () => (await labels(request, tone.id))[1].end_s).toBeGreaterThan(before);

  // Delete with the keyboard, then undo.
  await panel.getByTestId('label-row').first().locator('button[aria-expanded]').click();
  await page.getByRole('heading', { level: 1 }).click();
  await page.keyboard.press('Delete');
  await expect(panel.getByTestId('label-row')).toHaveCount(1);
  await page.keyboard.press('ControlOrMeta+z');
  await expect(panel.getByTestId('label-row')).toHaveCount(2);

  await page.keyboard.press('?');
  await expect(page.getByRole('dialog', { name: 'Keyboard shortcuts' })).toBeVisible();
  await page.keyboard.press('Escape');

  const classes = await (await request.get('/api/v1/label-classes')).json();
  const made = classes.find((c: { name: string }) => c.name === className);
  await request.delete(`/api/v1/label-classes/${made.id}`);
});

test('import a label file', async ({ page, tone }) => {
  await openRecording(page, tone);
  await page.getByRole('tabpanel').getByRole('button', { name: 'Import' }).click();
  const dialog = page.getByRole('dialog', { name: 'Import labels' });
  await dialog.getByLabel('Format').selectOption('audacity');
  await dialog.locator('input[type="file"]').setInputFiles({
    name: 'track.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('1.000000\t2.000000\timported one\n3.000000\t4.000000\timported two\n'),
  });
  await dialog.getByRole('button', { name: 'Import' }).click();
  await expect(page.getByTestId('label-row')).toHaveCount(2);
});
