# OpenAudio tool for Open WebUI

`openaudio_tools.py` lets a chat model clean, separate, transcribe, label, describe and question the audio or
video files a user attaches, and search the server's recordings, through OpenAudio's `/v1` tool API.

## Set up

1. In OpenAudio's `.env` set `API_TOKEN`, set `OPENWEBUI_NETWORK` to the Docker network of Open WebUI, append
   `:docker-compose.openwebui.yml` to `COMPOSE_FILE`, then `./openaudio.sh start`. The API is now
   `http://openaudio-api:8080` on that network.
2. In Open WebUI, create a tool under Workspace, Tools and paste `openaudio_tools.py`. Or install it with your own
   script, using `openaudio_tools.valves.json` (it expects `OPENAUDIO_API_TOKEN` to be substituted).
3. Set the Valves: `base_url` and `api_key` (the value of `API_TOKEN`).
4. Enable the tool for a model that supports native function calling. The tool reads uploaded files, so it must
   run inside Open WebUI, not in a tool sandbox.
5. Set `PUBLIC_BASE_URL` in OpenAudio's `.env` to the address people open in a browser, so the links in answers
   work.

## What it offers

| Method | What it does |
| --- | --- |
| `list_audio_operations()` | The operations of the server, with their options and whether each is ready. |
| `clean_audio(file_id, strength)` | Removes noise from speech. |
| `separate_audio(prompt, file_id)` | Takes one sound out; returns it and the rest. |
| `transcribe_audio(file_id, language)` | Transcript with times. |
| `label_audio(file_id)` | Speech regions, speakers, transcript and sound events. |
| `describe_audio(file_id)` | Captions of what is heard. |
| `ask_audio(question, file_id, engine)` | An AI answer: `listen` hears the audio, `read` uses only its analysis. |
| `find_clip(file_id)` | Where the attached clip (up to 60 s) occurs in OpenAudio's recordings. |
| `search_audio(query, limit)` | Recordings with the sound described, and the times; needs no file. |
| `run_audio_operation(operation, file_id, options)` | Any other listed operation; `options` is a JSON object. |
| `audio_job_status(job_id)` | Results of a job that was still running. |

`search_audio` and `find_clip` look through every recording on the OpenAudio server, which has no user
accounts: give the tool only to users who may see all of them.

Only files the user attached in that chat are read, and only their own. Results are saved as Open WebUI files (so
they can be played and downloaded in the chat) and the answer links to the recording in OpenAudio. A job that takes
longer than `max_wait_s` answers with its job id.

## Test

`pytest integrations/openwebui/tests` runs the tool against a fake OpenAudio server and stand-ins for the Open
WebUI modules it imports.
