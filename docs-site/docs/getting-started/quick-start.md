---
sidebar_position: 2
---

# Quick start

Read [Requirements](../installation/requirements.md) first. In short: Linux on x86_64, Docker Engine with the
Compose plugin 2.24.4 or newer, `curl`, and about 47 GB of disk for images and all models. An NVIDIA GPU is
optional.

## One-line install

```bash
curl -fsSL https://raw.githubusercontent.com/davidamacey/OpenAudio/v0.2.0/setup-openaudio.sh | bash
cd ~/openaudio
./openaudio.sh start
```

The installer fetches the compose files and scripts into `~/openaudio` (it asks), writes `.env` with new
passwords, pulls the images and downloads the models.

## From a clone

```bash
git clone https://github.com/davidamacey/OpenAudio.git
cd OpenAudio
./setup-openaudio.sh
./openaudio.sh start
```

Both ways use the published images. See [Install](../installation/install.md) for the other options.

## First start

`./openaudio.sh start` returns when the services are healthy. The API prepares the database on the way.

Check each service:

```bash
./openaudio.sh health
```

Then open the app:

| What | Address |
| --- | --- |
| Web app | `http://localhost:5473` |
| Interactive API documentation | `http://localhost:5474/docs` |

There are no user accounts, and the web app and API listen on every network interface. Run OpenAudio on a
network you trust, or set `API_BIND_ADDRESS=127.0.0.1` in `.env`. Setup generates `API_TOKEN`, which protects
`/v1`. Any device on your network can open it by IP address or machine name; only a public domain name
pointing at it has to be added to `ALLOWED_HOSTS`.

## Next

- [Download the models](../installation/download-models.md), including the gated ones that need a Hugging Face
  token.
- [Upload and clean your first recording](./first-recording.md).
