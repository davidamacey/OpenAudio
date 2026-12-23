---
sidebar_position: 3
---

# Your first recording

This walk uploads one file, cleans it and compares the result. Noise removal runs on the CPU, so it works
without a GPU.

## 1. Upload

1. Open `http://localhost:5473`. The **Library** page opens.
2. Press **Upload**.
3. Drag an audio or video file into the dialog, or choose one.

The upload is checked and converted, and the recording appears in the library. With **Analyze after upload**
ticked, analysis jobs start too.

> Screenshot pending: the Add audio dialog with a file being uploaded.

## 2. Open it

Press **Open** on the recording card. The workbench shows the waveform, the label lanes and a row of tabs.

![The workbench with waveform and label lanes](/img/screenshots/workbench.png)

## 3. Clean it

1. Open the **Clean** tab.
2. Set **Noise removal** and **Level the loudness** (the defaults are 70% and -16 LUFS).
3. Run it.
4. Compare the two versions with the A/B player, and keep the one you want.

The cleaned audio is a new recording named after the original with "(cleaned)". The original is not changed.

Cleaning asks for quality scores by default. Those need the GPU. Untick **Score quality before and after** on a
machine without one.

## Next

- [Cleaning](../user-guide/cleaning.md) explains the settings.
- [Analysis](../user-guide/analysis.md) lists what can run on a recording.
- [Labelling](../user-guide/labelling.md) shows how to fix what a model got wrong.
