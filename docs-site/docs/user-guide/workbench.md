---
sidebar_position: 3
---

# Workbench

The workbench is the page of one recording.

![The workbench: waveform, label lanes and tabs](/img/screenshots/workbench.png)

## Layout

- **Header:** the Analyze menu, Export, rename and delete.
- **Waveform** with play controls and zoom. A spectrogram can be shown as well.
- **Range bar:** appears when you pick a range, with actions for it, such as label, extract, redact, export and
  find similar.
- **Label lanes:** one lane per kind of mark, such as speakers, speech and overlap.
- **Tabs:** Labels, Transcript, Speakers, Measure, Ask, Find, Clean, Extract, Edit and Jobs.

Drag on the waveform or a lane to pick a range, or press `[` and `]` at the playhead.

A link can open a recording at a time or on a tab, with `?t=` and `?tab=` on the recording's address.

## Keyboard shortcuts

| Key | Action |
| --- | --- |
| Space | Play or pause |
| Left, Right | Move 1 s (with Shift, 0.1 s) |
| Up, Down | Previous or next label |
| `L` | Add a label |
| `[`, `]` | Set the start or end of the range |
| `S` | Split the label |
| `M` | Merge the ticked labels |
| Delete or Backspace | Delete |
| Ctrl+Z | Undo |
| Escape | Clear |
| `?` | Show the shortcuts |

A label class can have its own one-character key.

## Measure

The **Measure** tab shows the [sound quality](./analysis.md#quality-scores) and voice measurements: pitch, formants, clarity (harmonics-to-noise ratio),
jitter and shimmer. Measure a selection of up to 30 seconds, or each speaker. A selection is measured with
Praat, on the CPU. Each speaker is measured by the audio engine, over all turns but at most the first minute of
one; without the engine, figures from before stay and no new ones are made. The two ways differ a little, so
compare speakers with speakers.
