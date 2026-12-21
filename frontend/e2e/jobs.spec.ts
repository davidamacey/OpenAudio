import { expect, JOB_TIMEOUT, test } from './support';

test('cancel a waiting job from the jobs page and retry it', async ({ page, request, speech }) => {
  // The GPU worker takes one job at a time, so the second of these waits.
  const start = async () => {
    const res = await request.post(`/api/v1/recordings/${speech.id}/analyze`, {
      data: { steps: ['diarization', 'transcription', 'events', 'emotion'] },
    });
    return (await res.json()).id as string;
  };
  await start();
  const second = await start();
  const status = async () => (await (await request.get(`/api/v1/jobs/${second}`)).json()).status;

  await page.goto('/jobs');
  // Only this test's recording: other people's jobs are left alone.
  const own = page.getByRole('listitem').filter({ has: page.locator(`a[href="/r/${speech.id}"]`) });
  await own
    .first()
    .getByRole('button', { name: /^Cancel/ })
    .click();
  await expect.poll(status, { timeout: JOB_TIMEOUT }).toBe('cancelled');

  await page.getByLabel('Status').selectOption('cancelled');
  await own
    .first()
    .getByRole('button', { name: /^Retry/ })
    .click();
  await page.getByLabel('Status').selectOption('');
  await expect(own.first().getByTestId('job')).toHaveAttribute('data-status', 'succeeded', {
    timeout: JOB_TIMEOUT,
  });
});
