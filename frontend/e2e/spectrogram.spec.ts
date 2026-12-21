import { dragRange, expect, openRecording, test } from './support';

test('spectrogram: draw the picked range with pitch and formants, on both scales', async ({
  page,
  speech,
}) => {
  await openRecording(page, speech);
  await page.getByRole('button', { name: 'Spectrogram' }).click();
  await dragRange(page, 0.1, 0.4);

  await expect(page.getByTestId('frequency-axis')).toContainText('8 kHz');
  const picture = page.getByTestId('spectrogram');
  await expect(picture).toHaveAttribute('data-drawn', 'true');
  // Not blank: the biggest canvas holds many colours.
  await expect
    .poll(() =>
      picture.locator('canvas').evaluateAll((canvases) => {
        const [biggest] = (canvases as HTMLCanvasElement[]).sort(
          (a, b) => b.width * b.height - a.width * a.height
        );
        if (!biggest?.width) return 0;
        const { data } = biggest
          .getContext('2d')!
          .getImageData(0, 0, biggest.width, biggest.height);
        const colours = new Set<number>();
        for (let i = 0; i < data.length; i += 4 * 97) {
          colours.add((data[i] << 16) | (data[i + 1] << 8) | data[i + 2]);
        }
        return colours.size;
      })
    )
    .toBeGreaterThan(20);
  await expect(picture.locator('[data-track="f0"]')).toHaveAttribute('d', /M/);
  await page.screenshot({ path: 'e2e/.artifacts/screenshots/spectrogram-mel.png', fullPage: true });

  const scale = page.getByRole('radiogroup', { name: 'Frequency scale' });
  await scale.getByRole('radio', { name: 'Linear' }).click();
  await expect(picture).toHaveAttribute('data-drawn', 'true');
  await expect(picture.locator('[data-track="f0"]')).toHaveAttribute('d', /M/);

  await page.getByRole('tab', { name: 'Measure' }).click();
  await expect(page.getByRole('tabpanel').getByTestId('measures')).toContainText(/\d+ Hz/);
});
