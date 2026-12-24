---
sidebar_position: 11
---

# Ask questions

The **Ask** tab answers questions about a recording, or a range of it. There are two engines.

| Engine | What it gets | What it needs |
| --- | --- | --- |
| **Listen** | The audio. A small audio-language model (Voxtral Mini) hears it. | A GPU and the Voxtral model |
| **Read** | The text of the analysis: transcript, speakers, events and emotion. It does not hear the audio. | `TEXT_LLM_URL` set to a language model server |

Each answer says which engine made it. Answers can be wrong.

> Screenshot pending: the Ask tab with a question and an answer.

## Listen

- Hears at most `ASK_MAX_AUDIO_S` seconds (600 by default) in one question. Pick a range for longer recordings.
- Needs about 11 GB of GPU memory beside the audio engine. Where there is no room it is off, and the tab says why:
  [Which card does what](../installation/gpu-cards.md).

## Read

Point `TEXT_LLM_URL` at an OpenAI-compatible server, for example vLLM:

```ini
TEXT_LLM_URL=http://host.docker.internal:8000/v1
```

`host.docker.internal` reaches a server on the same host. An empty `TEXT_LLM_MODEL` takes the server's first
model. Read questions work without a GPU in OpenAudio. See
[Configuration](../configuration/environment-variables.md#questions-and-search).

Analyze the recording first: the Read engine only knows what the analysis found.

## Captions

**Describe the audio** writes short captions of what is heard, with times. It uses the Listen model.
