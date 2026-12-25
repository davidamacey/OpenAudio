---
sidebar_position: 4
---

# Cleaning

Cleaning removes background noise from speech. The audio engine does it, on the whole recording at once.
An install without the engine (`GPU_DEVICE_ID=none`) cannot clean, and says so.

## Steps

Open the **Clean** tab of a recording:

1. **Choose** the settings.
2. **Run.** Progress shows in the tab.
3. **Compare and keep.** Switch between the original and the cleaned audio with the A/B player.

The result is a new recording with "(cleaned)" after its name. The original is not changed. You can clean again
with other settings and pick between the versions.

> Screenshot pending: the Clean tab with the A/B comparison.

## Settings

| Setting | Meaning | Default in the app |
| --- | --- | --- |
| Noise removal | How much of the cleaned signal replaces the original. Lower keeps more of the room. | 70% |
| Level the loudness | Set the loudness to a target in LUFS: Streaming -14, Podcast -16, Broadcast -23, or a value from -40 to -5. The true peak is held at -1 dBTP. | on, -16 |
| Score quality before and after | Score the [speech quality](./analysis.md#quality-scores) of both, and rate their sound too when **Sound quality** is ticked in the settings. Needs the GPU. | on |

Through the API, the strength default is 1.0.

## Several recordings

Tick recordings in the library and press **Clean**. It runs as a [batch job](./jobs.md).
