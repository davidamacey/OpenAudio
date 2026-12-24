import {
  download,
  dragRange,
  expect,
  finishJob,
  JOB_TIMEOUT,
  openRecording,
  succeeded,
  test,
} from './support';

test('extract: pick a range, describe the sound, audition and keep both halves', async ({
  page,
  speech,
}) => {
  await openRecording(page, speech, 'extract');
  await dragRange(page, 0.2, 0.5);
  const panel = page.getByRole('tabpanel');
  await panel.getByRole('button', { name: /^Work on/ }).click();
  await expect(panel.getByRole('radio', { name: 'Only a part' })).toBeChecked();
  await panel.getByLabel('What should be pulled out?').fill('speech');
  await panel.getByRole('button', { name: 'Extract', exact: true }).click();
  await succeeded(panel);

  const compare = panel.getByTestId('ab-compare');
  const play = compare.getByRole('button', { name: 'Play the comparison' });
  await expect(play).toBeEnabled();
  await play.click();
  const position = compare.getByRole('slider', { name: 'Position in the comparison' });
  await expect(position).not.toHaveValue('0');
  for (const name of ['Original', 'The rest', 'The sound']) {
    await compare.getByRole('radio', { name }).click();
    await expect(compare.getByRole('radio', { name })).toHaveAttribute('aria-checked', 'true');
    // Switching keeps playing.
    await expect(compare.getByRole('button', { name: 'Pause the comparison' })).toBeVisible();
  }
  await compare.getByRole('button', { name: 'Pause the comparison' }).click();

  const details = panel.getByTestId('how-made');
  await details.getByText('How this was made').click();
  await expect(details).toContainText('speech');
  await expect(details).toContainText(/Licence\s*SAM/);
  await expect(details).toContainText(/Watermark\s*(Yes|No)/);

  const results = panel.getByTestId('result');
  await expect(results).toHaveCount(2);
  const first = results.first();
  await first.getByRole('textbox').fill(`${speech.name} pulled`);
  await first.getByRole('textbox').press('Tab');
  await expect(page.getByText('Name saved').first()).toBeVisible();
  const audio = await download(page, first.getByRole('link', { name: /^Download/ }));
  expect(audio.length).toBeGreaterThan(1000);
});

test('extract: mark where the sound is with the keyboard alone', async ({
  page,
  request,
  speech,
}) => {
  await openRecording(page, speech, 'extract');
  const panel = page.getByRole('tabpanel');
  await panel.getByLabel('What should be pulled out?').focus();
  await page.keyboard.type('speech');
  await panel.getByLabel('Start of the sound').focus();
  await page.keyboard.type('0.5');
  await page.keyboard.press('Tab');
  await page.keyboard.type('0:02');
  await page.keyboard.press('Enter');
  const spans = panel.getByTestId('spans');
  await expect(spans.getByRole('listitem')).toHaveText(['0:00.500 to 0:02.000']);
  await expect(page.getByTestId('waveform').getByText('sound')).toBeVisible();

  await panel.getByRole('button', { name: 'Extract', exact: true }).focus();
  const [sent] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith('/separate')),
    page.keyboard.press('Enter'),
  ]);
  expect(sent.status(), await sent.text()).toBe(202);
  const job = await sent.json();
  expect(job.params.sound_spans).toEqual([{ start_s: 0.5, end_s: 2 }]);
  await finishJob(request, job.id);
});

test('extract: cancel a running extraction', async ({ page, request, speech }) => {
  await openRecording(page, speech, 'extract');
  const panel = page.getByRole('tabpanel');
  await panel.getByLabel('What should be pulled out?').fill('speech');
  await panel.getByRole('radio', { name: 'Best' }).click();
  const [sent] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith('/separate')),
    panel.getByRole('button', { name: 'Extract', exact: true }).click(),
  ]);
  const { id } = await sent.json();
  await panel.getByRole('button', { name: 'Cancel Extract' }).click();
  await expect(panel.getByTestId('job')).toHaveAttribute('data-status', 'cancelled', {
    timeout: JOB_TIMEOUT,
  });
  expect((await (await request.get(`/api/v1/jobs/${id}`)).json()).status).toBe('cancelled');
  await expect(panel.getByTestId('result')).toHaveCount(0);
  await expect(panel.getByRole('button', { name: 'Extract', exact: true })).toHaveAttribute(
    'aria-disabled',
    'false'
  );
});
