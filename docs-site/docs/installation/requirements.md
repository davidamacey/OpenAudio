---
sidebar_position: 1
---

# Requirements

## Needed

- Linux on x86_64.
- Docker Engine with the Compose plugin, version 2.24.4 or newer (tested with 5.8).
- `curl`.
- Disk: about 11 GB for the images and 31 GB for the full set of models, plus your audio.

## Optional: an NVIDIA GPU

- An NVIDIA GPU with 8 GB of memory or more, with a working driver.
- The
  [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html),
  so Docker can give the card to a container.

Some models need more than 8 GB. The model catalog gives about 10.5 GB for Voxtral Mini, the model behind
"Listen" questions and captions. It runs beside the audio engine on a card of 24 GB, or on a second card:
[Which card does what](./gpu-cards.md).

Without a GPU the app still starts. See [Without a GPU](./without-a-gpu.md).

## File ownership

The containers run as user 1000. If your user has another id, give user 1000 write access to the model store
folder (`MODEL_STORE_DIR`). Without it the models cannot be downloaded.

## Ports

| Port | Service | Listens on |
| --- | --- | --- |
| 5473 | Web app | `API_BIND_ADDRESS` (all interfaces by default) |
| 5474 | API | `API_BIND_ADDRESS` (all interfaces by default) |
| 5475 | Flower (task monitor) | 127.0.0.1 |
| 5476 | PostgreSQL | 127.0.0.1 |
| 5477 | Redis | 127.0.0.1 |

All five can be changed in `.env`. See [Configuration](../configuration/environment-variables.md).
