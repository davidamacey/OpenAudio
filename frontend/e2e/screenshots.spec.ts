/** Every page at desktop and phone width: no script errors, no sideways scrolling. */
import { analyze, expect, test } from './support';

const SIZES = [
  { name: 'desktop', width: 1440, height: 900 },
  { name: 'phone', width: 430, height: 932 },
];

test('screenshot every page at 1440 and 430', async ({ page, request, speech }) => {
  await analyze(request, speech.id, [
    'vad',
    'diarization',
    'language',
    'transcription',
    'voice',
    'embed',
  ]);
  const made = await request.post('/api/v1/collections', {
    data: { name: `e2e shots ${Date.now()}` },
  });
  const collection = await made.json();
  await request.post(`/api/v1/collections/${collection.id}/recordings`, {
    data: { ids: [speech.id] },
  });

  const pages: [string, string][] = [
    ['library', '/library'],
    ['collections', '/collections'],
    ['collection', `/collections/${collection.id}`],
    ['speakers', '/speakers'],
    ['search', '/search'],
    ['search-results', '/search?q=A+person+speaks.'],
    ['search-clip', '/search?mode=clip'],
    ['jobs', '/jobs'],
    ['review', '/review'],
    ['exports', '/exports'],
    ['models', '/models'],
    ['settings', '/settings'],
    ...[
      'labels',
      'transcript',
      'speakers',
      'measure',
      'ask',
      'find',
      'clean',
      'extract',
      'edit',
      'jobs',
    ].map((tab): [string, string] => [`recording-${tab}`, `/r/${speech.id}?tab=${tab}`]),
  ];

  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(`${page.url()}: ${error.message}`));
  for (const size of SIZES) {
    await page.setViewportSize(size);
    for (const [name, path] of pages) {
      await page.goto(path);
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      await expect(page.getByRole('status', { name: 'Loading' })).toHaveCount(0);
      await page.waitForLoadState('networkidle').catch(() => {});
      await page.screenshot({
        path: `e2e/.artifacts/screenshots/${size.name}-${name}.png`,
        fullPage: true,
      });
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      );
      expect.soft(overflow, `${name} scrolls sideways at ${size.width}px`).toBeLessThanOrEqual(0);
    }
  }
  expect(errors).toEqual([]);
  await request.delete(`/api/v1/collections/${collection.id}`);
});
