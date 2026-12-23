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

// Captions are heard by the listen engine, which is off on a GPU whose budget is below its model.
test('ask: captions, a question for each ready engine, and a reason for the others', async ({
  page,
  request,
  speech,
}) => {
  const engines: Engine[] = await (await request.get('/api/v1/ask/engines')).json();
  const listen = engines.find((e) => e.engine === 'listen');
  expect(listen).toBeDefined();

  await openRecording(page, speech, 'ask');
  await dragRange(page, 0.1, 0.5);
  const panel = page.getByRole('tabpanel');
  const off = (label: string) =>
    panel.getByTestId('engine-off').filter({ hasText: `${label} is off` });
  const describeAudio = panel.getByRole('button', { name: 'Describe the audio' });
  if (listen?.ready) {
    await describeAudio.click();
    await expect(panel.getByTestId('caption').first()).toBeVisible({ timeout: JOB_TIMEOUT });
  } else {
    await expect(describeAudio).toHaveAttribute('aria-disabled', 'true');
    expect(listen?.reason).toBeTruthy();
    await expect(off('Listen')).toContainText(String(listen?.reason));
  }

  const choice = panel.getByRole('radiogroup');
  for (const { engine, ready, reason } of engines) {
    const label = engine === 'listen' ? 'Listen' : 'Read';
    const radio = choice.getByRole('radio', { name: label });
    await expect(radio).toBeEnabled({ enabled: ready });
    if (!ready) {
      await expect(off(label)).toContainText(reason ?? 'not set up');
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
