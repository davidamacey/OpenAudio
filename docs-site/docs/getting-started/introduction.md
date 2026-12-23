---
sidebar_position: 1
---

# Introduction

OpenAudio cleans, extracts, analyses and labels audio on your own machine. It needs no cloud service.

It is a web app with a tool API. It runs as a set of Docker containers.

## What it does

- **Clean.** Remove background noise, set loudness and compare before and after.
- **Extract.** Describe a sound, such as "car horn", and get it and everything else as new recordings.
- **Label.** Mark who spoke when, speech, sound events, emotion and words. Every mark can be edited by hand.
- **Understand.** Spectrogram and voice measurements, speech quality scores, the language of each turn, and a
  hint when a voice sounds synthetic.
- **Find.** Search by describing a sound, find where a clip occurs in other recordings, and spot duplicates.
- **Ask.** Put a question about a recording to a small audio model, or to a language model you run yourself.
- **Organise.** Collections, people recognised across recordings, batch work and microphone recording.
- **Automate.** A tool API under `/v1` that a chat assistant such as Open WebUI can call.

Originals are never changed. Every cleaned or cut version is a new recording linked to its source.

![The Library page with recording cards](/img/screenshots/library.png)

## Before you install

- OpenAudio has no user accounts. Run it on a network you trust. See [Security](../installation/security.md).
- Most analysis needs an NVIDIA GPU. See [Without a GPU](../installation/without-a-gpu.md).
- Each model keeps its own licence. Some are non-commercial. See [Models](../models/overview.md).
- Scores and hints from a model, such as quality or synthetic voice, are not proof.

## Where to go next

1. [Quick start](./quick-start.md) installs and starts the app.
2. [Your first recording](./first-recording.md) uploads a file and cleans it.
3. The [user guide](../user-guide/library.md) has one page per area of the app.
