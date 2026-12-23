---
sidebar_position: 5
---

# Security

OpenAudio has no user accounts. It is meant for a trusted network. Do not expose it to the internet.

## What is open

- Anyone who can reach the web app or the API can see, change and delete every recording.
- The `/api/v1` routes have no authentication.
- The `/v1` tool API needs a bearer token when `API_TOKEN` is set. Setup generates one while it is empty; an
  install whose `API_TOKEN` is empty leaves `/v1` open.
- The web app and the API listen on every network interface by default.
- PostgreSQL, Redis and Flower listen on 127.0.0.1 only. Flower has no login.

## What to do

| Goal | Setting |
| --- | --- |
| Keep the app on this machine only | `API_BIND_ADDRESS=127.0.0.1` |
| Require a token on `/v1` | `API_TOKEN=` a long random value |
| Limit which browser origins may call the API | `CORS_ALLOW_ORIGINS=` a comma-separated list; `*` is refused |
| Open the app by a public domain name | `ALLOWED_HOSTS=` a comma-separated list of names |

## Web pages in your browser

Another site open in your browser cannot use OpenAudio for you:

- A request that changes something (POST, PUT, PATCH, DELETE) from another site's page is refused with 403,
  unless that site's origin is in `CORS_ALLOW_ORIGINS`. The browser's `Sec-Fetch-Site` header says where a
  request comes from; older browsers are judged by `Origin`.
- A browser request must name a host no attacker's page can be served from: an IP address, a bare machine
  name such as `my-server`, a name ending in `.local`, `.lan`, `.home`, `.home.arpa` or `.internal`, the host
  of `PUBLIC_BASE_URL`, or a name in `ALLOWED_HOSTS`. Any other public domain name gets 400, which stops DNS
  rebinding (a page that re-points its own name at your machine). So any device on your network can open it
  without a list; add a public name you point at it (for example a Tailscale `ts.net` name) to `ALLOWED_HOSTS`.
- `POST /v1/jobs` takes only JSON or a multipart form, so a page cannot send it as plain text.

Programs that are not browsers, such as Open WebUI, scripts and `curl`, send no `Origin` header and are not
affected.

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
