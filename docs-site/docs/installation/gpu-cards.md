---
sidebar_position: 5
---

# Which card does what

Two parts of OpenAudio work on an NVIDIA card: the audio engine, and the GPU worker. The GPU worker has Voxtral, the
model that hears the audio for "Listen" questions and captions. Voxtral needs about 11 GB. Setup decides where it
runs, so that it never takes memory the engine counts on, and writes the result to `LISTEN_LAYOUT` in `.env`.

## The three layouts

| Layout | When | What setup writes |
| --- | --- | --- |
| Two cards, each its own | You name two cards | `LISTEN_LAYOUT=own` |
| One card, shared | The card has room for the engine's models and 11 GB more: 24 GB is enough, 16 GB is not | `LISTEN_LAYOUT=shared`, `GPU_MEMORY_LIMIT_GB` and `ENGINE_RESERVED_EXTERNAL_MB` |
| Voxtral off | Everything else, for example one card of 12 GB | `LISTEN_LAYOUT=off_...` with the reason |

On a shared card the 11 GB are always kept for Voxtral, also while it is unloaded. The engine plans its memory once,
when it starts, and must not find it gone later. The worker's cap and the engine's reservation belong together:
compose refuses a reservation without a cap.

Setup asks the engine itself how much its models need. When it cannot ask, because the image is not there yet or setup ran
with `--env-only`, Voxtral stays off and setup says so. Run `./setup-openaudio.sh` again later.

## Choose the cards

`nvidia-smi -L` lists the cards. One card for everything:

```bash
GPU_DEVICE_ID=1 ./setup-openaudio.sh
```

Two cards, for the engine and for the GPU worker:

```bash
ENGINE_GPU_DEVICE_ID=1 LISTEN_GPU_DEVICE_ID=2 ./setup-openaudio.sh
```

Give Voxtral the smaller one; it needs a card of 12 GB or more. While one of the two settings is empty, that part uses
`GPU_DEVICE_ID`, so an `.env` with only that setting works as before. Then restart: `./openaudio.sh restart`.

## A limit for the engine

By default the engine uses the whole card and gives way where other programs are on it. To keep it to a part, name the
most it may take, in MiB, and restart:

```bash
OT_ENGINE__GPU__VRAM_BUDGET_MB=15000 ./setup-openaudio.sh --no-models
./openaudio.sh restart
```

Setup then looks again whether Voxtral has room, which counts what lies outside the limit. The engine's first models need
about 6 GB, and 8 to 9 GB with Whisper at full speed. With too low a limit, or one above the card's memory, the engine does not
start, and `./openaudio.sh logs ot-engine` names the lowest that works. To take the limit away, delete the line from
`.env`, run setup again and restart. A second engine has the same limit on its own card.

## A second engine

Extraction by description takes the memory it finds, so with one engine it and speech take turns. A second engine, on a
card of its own, does noise removal and extraction while the first goes on with speech:

```bash
ENGINE_SOUND_GPU_DEVICE_ID=2 ./setup-openaudio.sh
./openaudio.sh engine-models --choose
./openaudio.sh restart
```

`ENGINE_SOUND_GPU_DEVICE_ID=none ./setup-openaudio.sh` goes back to one. The engine's own card is refused: two engines
do not share a card. [The audio engine](https://github.com/davidamacey/OpenAudio/blob/main/docs/engine.md) has the
layouts, the memory they need, and what each reason code means.

## The engine of OpenTranscribe

If OpenTranscribe runs on the same machine, OpenAudio can use its engine and start none:

```bash
./setup-openaudio.sh --engine shared --opentranscribe ~/OpenTranscribe
./openaudio.sh start
```

OpenTranscribe must run with `--with-engine-share openaudio`. `GPU_DEVICE_ID` is then the GPU worker's card alone, and may be
`none`. Voxtral needs a card that the shared engine does not use. `./setup-openaudio.sh --engine own` goes back, and no
recording or result is lost. All steps, and what changes:
[The audio engine](https://github.com/davidamacey/OpenAudio/blob/main/docs/engine.md#the-engine-of-opentranscribe).

## What "off" means

"Listen" questions and captions are not offered, and the Ask tab, the step list and the API say why. No job is queued for
them. An analysis with captions among its steps does the other steps and marks captions as skipped.

"Read" questions still work: they need a text model at `TEXT_LLM_URL`, not a card. See
[Ask questions](../user-guide/ask.md#read).

| `LISTEN_LAYOUT` | Reason |
| --- | --- |
| `off_no_room` | The card is too small. Use a larger one, or a second one. |
| `off_need_unknown` | The engine could not be asked what it needs. Run setup again. |
| `off_sound_card` | The card you named for Voxtral is the second engine's, which takes all the memory it finds. Name another. |
| `off_shared_engine` | OpenTranscribe's engine works on that card, or did not run to say which card it has. Name another, or start it and run setup again. |
| `off` | You switched it off. |

To switch it off yourself: `LISTEN_LAYOUT=off ./setup-openaudio.sh`. Setup keeps that. To have setup decide again:
`LISTEN_LAYOUT=auto ./setup-openaudio.sh`.
