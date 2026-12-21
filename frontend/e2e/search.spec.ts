import {
  analyze,
  dragRange,
  expect,
  finishJob,
  openRecording,
  remove,
  speechWav,
  test,
  upload,
} from './support';

/** The speech backwards: audio no other recording holds, so a clip of it is found only here. */
function backwards(wav: Buffer): Buffer {
  const out = Buffer.from(wav);
  let at = 12;
  while (out.toString('ascii', at, at + 4) !== 'data') at += 8 + out.readUInt32LE(at + 4);
  const start = at + 8;
  const frame = out.readUInt16LE(32);
  const frames = Math.floor(out.readUInt32LE(at + 4) / frame);
  for (let i = 0; i < frames; i++) {
    const from = start + (frames - 1 - i) * frame;
    wav.copy(out, start + i * frame, from, from + frame);
  }
  return out;
}

test('search: by description, by a picked range and by an uploaded clip', async ({
  page,
  request,
}) => {
  const speech = await upload(request, backwards(speechWav()), 'backwards');
  await analyze(request, speech.id, ['embed']);
  const made = await request.post('/api/v1/collections', {
    data: { name: `e2e search ${Date.now()}` },
  });
  const collection = await made.json();
  await request.post(`/api/v1/collections/${collection.id}/recordings`, {
    data: { ids: [speech.id] },
  });

  await page.goto('/search');
  await expect(page.getByText('Search by what you hear')).toBeVisible();
  await page.getByLabel('Collection').selectOption(collection.id);
  await page.getByRole('searchbox', { name: 'Describe the sound' }).fill('A person speaks.');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  const result = page.getByTestId('search-result').filter({ hasText: speech.name });
  await expect(result).toBeVisible({ timeout: 60_000 });
  await result.getByTestId('range-chip').first().getByRole('button', { name: /^Play/ }).click();
  await result.getByTestId('range-chip').first().getByRole('link').click();
  await expect(page).toHaveURL(new RegExp(`/r/${speech.id}\\?t=`));

  await openRecording(page, speech);
  await dragRange(page, 0.1, 0.5);
  await page.getByRole('button', { name: 'Find similar' }).click();
  await expect(page.getByText('Sounds like')).toBeVisible();
  // Its own recording is left out of what sounds like it.
  await expect(page.getByTestId('search-result').filter({ hasText: speech.name })).toHaveCount(0);

  const clip = await request.get(`/api/v1/recordings/${speech.id}/excerpt?start_s=1&end_s=9`);
  expect(clip.status()).toBe(200);
  await page.goto('/search?mode=clip');
  await page
    .locator('input[type="file"]')
    .setInputFiles({ name: 'clip.wav', mimeType: 'audio/wav', buffer: await clip.body() });
  const started = page.waitForResponse((r) => r.url().endsWith('/api/v1/find-clip'));
  await page.getByRole('button', { name: 'Find this clip' }).click();
  await finishJob(request, (await (await started).json()).id);
  await expect(page.getByTestId('clip-match').filter({ hasText: speech.name })).toBeVisible();

  await request.delete(`/api/v1/collections/${collection.id}`);
  await remove(request, speech.id);
});
