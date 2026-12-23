---
sidebar_position: 5
---

# Security

OpenAudio has no user accounts. It is meant for a trusted network. Do not expose it to the internet.

## What is open

- Anyone who can reach the web app or the API can see, change and delete every recording.
- The `/api/v1` routes have no authentication.
- The `/v1` tool API needs a bearer token only when `API_TOKEN` is set.
- The web app and the API listen on every network interface by default.
- PostgreSQL, Redis and Flower listen on 127.0.0.1 only. Flower has no login.

## What to do

| Goal | Setting |
| --- | --- |
| Keep the app on this machine only | `API_BIND_ADDRESS=127.0.0.1` |
| Require a token on `/v1` | `API_TOKEN=` a long random value |
| Limit which browser origins may call the API | `CORS_ALLOW_ORIGINS=` a comma-separated list; `*` is refused |

If others need access over a network you do not control, put your own authentication in front of the app (for
example a reverse proxy with sign-in, or a VPN). OpenAudio does not provide it.

Microphone recording in the browser needs HTTPS or `localhost`.

With the [Open WebUI overlay](../integrations/open-webui.md), every container on that Docker network can use the
whole API.

## Privacy

Audio is processed on your machine. The runtime containers run with the model hubs switched offline and never
download models.

Text or audio leaves the machine only when you configure it:

- `TEXT_LLM_URL` sends the text of the analysis, never the audio, to the language model server you name.
- `TRANSCRIPTION_PROVIDER=opentranscribe` uploads the audio to your OpenTranscribe server.
- Importing from a URL downloads from that address.

## Report a problem

Report vulnerabilities privately through GitHub security advisories on the
[repository](https://github.com/davidamacey/OpenAudio/security).
