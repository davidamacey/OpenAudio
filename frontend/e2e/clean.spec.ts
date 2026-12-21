import { download, expect, openRecording, succeeded, test } from './support';

test('clean: choose, run, compare A and B, keep, download and label the result', async ({
  page,
  speech,
}) => {
  await openRecording(page, speech, 'clean');
  const panel = page.getByRole('tabpanel');
  await expect(panel.getByText('Nothing cleaned yet')).toBeVisible();

  await panel.getByRole('slider', { name: /Noise removal/ }).fill('0.8');
  await panel.getByRole('radio', { name: 'Podcast -16' }).click();
  await panel.getByRole('button', { name: 'Clean', exact: true }).click();
  await succeeded(panel);

  const compare = panel.getByTestId('ab-compare');
  const play = compare.getByRole('button', { name: 'Play the comparison' });
  await expect(play).toBeEnabled();
  await play.click();
  await compare.getByRole('radio', { name: 'Original' }).click();
  await expect(compare.getByRole('radio', { name: 'Original' })).toHaveAttribute(
    'aria-checked',
    'true'
  );
  // Switching keeps playing.
  await expect(compare.getByRole('button', { name: 'Pause the comparison' })).toBeVisible();
  await compare.getByRole('button', { name: 'Pause the comparison' }).click();

  const result = panel.getByTestId('result').first();
  const name = result.getByRole('textbox');
  await name.fill(`${speech.name} washed`);
  await name.press('Tab');
  await expect(page.getByText('Name saved').first()).toBeVisible();

  const audio = await download(page, result.getByRole('link', { name: /^Download/ }));
  expect(audio.length).toBeGreaterThan(1000);

  await result.getByRole('link', { name: /^Open and label/ }).click();
  await expect(
    page.getByRole('heading', { level: 1, name: `${speech.name} washed` })
  ).toBeVisible();
  await expect(page.getByRole('link', { name: `from ${speech.name}` })).toBeVisible();
});
