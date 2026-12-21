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
  const newest = page
    .getByRole('listitem')
    .filter({ has: page.getByTestId('job') })
    .first();
  await newest.getByRole('button', { name: /^Cancel/ }).click();
  await expect.poll(status, { timeout: JOB_TIMEOUT }).toBe('cancelled');

  await page.getByLabel('Status').selectOption('cancelled');
  const cancelled = page
    .getByRole('listitem')
    .filter({ has: page.getByTestId('job') })
    .first();
  await cancelled.getByRole('button', { name: /^Retry/ }).click();
  await page.getByLabel('Status').selectOption('');
  await expect(page.getByTestId('job').first()).toHaveAttribute('data-status', 'succeeded', {
    timeout: JOB_TIMEOUT,
  });
});
