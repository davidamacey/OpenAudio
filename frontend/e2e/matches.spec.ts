import {
  analyze,
  dragRange,
  expect,
  openRecording,
  remove,
  speechWav,
  succeeded,
  test,
  upload,
} from './support';

test('matches: a second copy is a duplicate, and a selection is found in it', async ({
  page,
  request,
  speech,
}) => {
  // The same speech with other trailing samples: another file holding the same audio.
  const copy = await upload(request, speechWav(), 'copy');
  try {
    await analyze(request, copy.id, ['fingerprint']);

    await openRecording(page, speech, 'find');
    const panel = page.getByRole('tabpanel');
    const match = panel.getByTestId('match').filter({ hasText: copy.name });
    await expect(match.getByText('Duplicate', { exact: true })).toBeVisible();

    await dragRange(page, 0.1, 0.5);
    await panel.getByRole('button', { name: 'Find this selection' }).click();
    await succeeded(panel.getByTestId('clip-results'));
    await expect(panel.getByTestId('clip-match').filter({ hasText: copy.name })).toBeVisible();
    await page.screenshot({ path: 'e2e/.artifacts/screenshots/matches.png', fullPage: true });

    await match.getByRole('link', { name: copy.name, exact: true }).click();
    await expect(page.getByRole('heading', { level: 1, name: copy.name })).toBeVisible();

    await page.goto('/library');
    await page.getByRole('searchbox', { name: 'Search recordings' }).fill(copy.name);
    // This card only: the library may hold other duplicates.
    const card = page.getByRole('article').filter({ hasText: copy.name });
    await expect(card.getByRole('link', { name: /duplicate/ })).toBeVisible();
  } finally {
    await remove(request, copy.id);
  }
});
