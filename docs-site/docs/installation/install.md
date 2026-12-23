---
sidebar_position: 2
---

# Install

## One line

```bash
curl -fsSL https://raw.githubusercontent.com/davidamacey/OpenAudio/main/setup-openaudio.sh | bash
cd ~/openaudio
./openaudio.sh start
```

The installer fetches the compose files and scripts into `~/openaudio`. Set `OPENAUDIO_DIR` to use another
folder.

## From a clone

```bash
git clone https://github.com/davidamacey/OpenAudio.git
cd OpenAudio
./setup-openaudio.sh
./openaudio.sh start
```

## What setup does

1. Copies `.env.example` to `.env` and generates the database and Redis passwords. Only you can read the file.
2. Asks for the model store folder and, optionally, a Hugging Face token.
3. Pulls the images that are missing.
4. Downloads the models. This is tens of gigabytes, and it asks first.

Running setup again keeps your `.env`. It fills in passwords that are still placeholders and warns about
settings nothing reads.

## Options

| Option | Meaning |
| --- | --- |
| `--yes` or `-y` | Install without questions. |
| `--no-models` | Do not download the models now. |
| `--env-only` | Write `.env` and stop. |
| `--build` | Build the images from the checkout instead of pulling them. Needs a clone. |
| `--dev` | Development mode: built from the checkout, with sources mounted and reload on change. Needs a clone. |
| `--new-passwords` | Generate new passwords. Only for an empty database volume. |
| `--help` | List the options. |

Use `--build` if an image cannot be pulled.

Any setting of `.env.example` that is set in the environment is written to `.env`:

```bash
MODEL_STORE_DIR=/srv/models GPU_DEVICE_ID=1 ./setup-openaudio.sh --yes
```

## Start

```bash
./openaudio.sh start
./openaudio.sh health
```

`start` returns when the services are healthy. It waits up to 900 seconds. The API migrates the database when it
starts.

`./openaudio.sh help` lists the other commands. See [Commands](../operations/commands.md).
