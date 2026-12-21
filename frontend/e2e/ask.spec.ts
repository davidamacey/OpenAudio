import { dragRange, expect, JOB_TIMEOUT, openRecording, test } from './support';

interface Engine {
  engine: 'listen' | 'read';
  ready: boolean;
  reason: string | null;
}

const LABEL = {
  listen: 'AI answer from the audio',
  read: 'it did not hear the audio',
};

test('ask: captions, a question for each ready engine, and a reason for the others', async ({
  page,
  request,
  speech,
}) => {
  const engines: Engine[] = await (await request.get('/api/v1/ask/engines')).json();
  expect(engines.find((e) => e.engine === 'listen')?.ready).toBe(true);

  await openRecording(page, speech, 'ask');
  await dragRange(page, 0.1, 0.5);
  const panel = page.getByRole('tabpanel');
  await panel.getByRole('button', { name: 'Describe the audio' }).click();
  await expect(panel.getByTestId('caption').first()).toBeVisible({ timeout: JOB_TIMEOUT });

  const choice = panel.getByRole('radiogroup');
  for (const { engine, ready, reason } of engines) {
    const radio = choice.getByRole('radio', { name: engine === 'listen' ? 'Listen' : 'Read' });
    await expect(radio).toBeEnabled({ enabled: ready });
    if (!ready) {
      await expect(panel.getByTestId('engine-off')).toContainText(reason ?? 'not set up');
      continue;
    }
    await radio.click();
    const question = `How many people speak? (${engine})`;
    await panel.getByRole('textbox', { name: 'Question' }).fill(question);
    await panel.getByRole('button', { name: 'Ask', exact: true }).click();
    const card = panel.getByTestId('question').filter({ hasText: question });
    await expect(card.getByText(LABEL[engine])).toBeVisible({ timeout: JOB_TIMEOUT });
  }

  await page.goto('/settings');
  await expect(page.getByTestId('engine')).toHaveCount(engines.length);
});
