---
sidebar_position: 1
---

# Open WebUI

The repository has a tool for [Open WebUI](https://github.com/open-webui/open-webui). With it, a chat model can
clean, separate, transcribe, label, describe and question the files a user attaches, and search the recordings on
the server. It calls the [`/v1` tool API](../api-reference/overview.md#the-tool-api).

## Set up

1. In OpenAudio's `.env`, find `API_TOKEN`. Setup generated it; set one if it is empty.
2. Set `OPENWEBUI_NETWORK` to the Docker network of Open WebUI.
3. Append `:docker-compose.openwebui.yml` to `COMPOSE_FILE`.
4. Run `./openaudio.sh start`. The API is now `http://openaudio-api:8080` on that network.
5. In Open WebUI, create a tool under Workspace, Tools and paste
   [`openaudio_tools.py`](https://github.com/davidamacey/OpenAudio/blob/main/integrations/openwebui/openaudio_tools.py).
6. Set the Valves: `base_url` and `api_key` (the value of `API_TOKEN`).
7. Enable the tool for a model that supports native function calling.
8. Set `PUBLIC_BASE_URL` in `.env` to the address people open in a browser, so links in answers work.

The tool reads uploaded files, so it must run inside Open WebUI, not in a tool sandbox.

To install it with your own script, use `openaudio_tools.valves.json`. It expects `OPENAUDIO_API_TOKEN` to be
substituted.

The one-line installer does not fetch the tool file. Take it from the repository.

A second instance is named after its project on the network, for example `openaudio2-api`.

## Methods

| Method | What it does |
| --- | --- |
| `list_audio_operations()` | The operations of the server, their options and whether each is ready. |
| `clean_audio(file_id, strength)` | Removes noise from speech. |
| `separate_audio(prompt, file_id)` | Takes one sound out; returns it and the rest. |
| `transcribe_audio(file_id, language)` | Transcript with times. |
| `label_audio(file_id)` | Speech regions, speakers, transcript and sound events. |
| `describe_audio(file_id)` | Captions of what is heard. |
| `ask_audio(question, file_id, engine)` | An AI answer: `listen` hears the audio, `read` uses only its analysis. |
| `find_clip(file_id)` | Where the attached clip (up to 60 s) occurs in the recordings. |
| `search_audio(query, limit)` | Recordings with the sound described, and the times. Needs no file. |
| `run_audio_operation(operation, file_id, options)` | Any other listed operation. `options` is a JSON object. |
| `audio_job_status(job_id)` | Results of a job that was still running. |

The tool's `ask_audio` uses `listen` by default. The API itself defaults to `read`.

## Who can see what

`search_audio` and `find_clip` look through every recording on the OpenAudio server, which has no user accounts.
Give the tool only to users who may see all of them.

Only files the user attached in that chat are read, and only their own. Results are saved as Open WebUI files,
and the answer links to the recording in OpenAudio. A job that takes longer than `max_wait_s` answers with its
job id.

With the network overlay, every container on that Docker network can reach the whole API, including the routes
without a token. See [Security](../installation/security.md).

## Valves

| Valve | Default |
| --- | --- |
| `base_url` | `http://openaudio-api:8080` |
| `api_key` | empty |
| `timeout_s` | 60 |
| `max_wait_s` | 600 |
| `max_file_mb` | 2048 |
| `max_result_mb` | 512 |

## Test

`pytest integrations/openwebui/tests` runs the tool against a fake OpenAudio server.
