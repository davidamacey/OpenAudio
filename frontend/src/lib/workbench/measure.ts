/** Where things sit on the spectrogram: which stretch it shows and the height of a frequency. */
import type { Region } from './region';

/** The most audio `/excerpt` sends, and `/measure` measures. */
export const MAX_EXCERPT_S = 120;
export const MAX_MEASURE_S = 30;
/** The top of the spectrogram. */
export const MAX_HZ = 8000;

export type Scale = 'mel' | 'linear';

/** The frequencies the axis names on each scale. */
export const FREQUENCY_TICKS: Record<Scale, number[]> = {
  mel: [0, 500, 1000, 2000, 4000, MAX_HZ],
  linear: [0, 2000, 4000, 6000, MAX_HZ],
};

// The mel formula of the wavesurfer spectrogram, so that drawn tracks sit on its harmonics.
const scaled: Record<Scale, (hz: number) => number> = {
  mel: (hz) => 2595 * Math.log10(1 + hz / 700),
  linear: (hz) => hz,
};

/** Pixels from the top of a picture `height` tall that shows 0 to `maxHz`. */
export function hzToY(hz: number, scale: Scale, height: number, maxHz = MAX_HZ): number {
  const share = scaled[scale](hz) / scaled[scale](maxHz);
  return height * (1 - Math.min(1, Math.max(0, share)));
}

/** The picked range, else the shown window, cut to what one excerpt may hold. */
export function spectrogramRange(region: Region | null, view: Region, time: number): Region {
  if (region) {
    return { start: region.start, end: Math.min(region.end, region.start + MAX_EXCERPT_S) };
  }
  if (view.end - view.start <= MAX_EXCERPT_S) return { ...view };
  // A long view shows the two minutes around the playhead.
  const start = Math.max(view.start, Math.min(time - MAX_EXCERPT_S / 2, view.end - MAX_EXCERPT_S));
  return { start, end: start + MAX_EXCERPT_S };
}

/**
 * An SVG path of one track, x in seconds from the first value. A line breaks where there is no
 * voice; `dots` draws each value alone, which round line caps show as a dot.
 */
export function trackPath(
  values: (number | null)[],
  step: number,
  y: (hz: number) => number,
  dots = false
): string {
  const at = (n: number) => Math.round(n * 1000) / 1000;
  let path = '';
  let joined = false;
  values.forEach((hz, i) => {
    if (!hz) return void (joined = false);
    const point = `${at(i * step)} ${at(y(hz))}`;
    const alone = dots || (!joined && !values[i + 1]);
    path += joined && !dots ? `L${point}` : `M${point}${alone ? 'h0' : ''}`;
    joined = true;
  });
  return path;
}
