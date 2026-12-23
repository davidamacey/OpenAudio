---
sidebar_position: 2
---

# About and licences

## OpenAudio

OpenAudio is open source under the GNU Affero General Public License, version 3 or later (AGPL-3.0). The source
is on [GitHub](https://github.com/davidamacey/OpenAudio).

![The About dialog of the app](/img/screenshots/about.png)

## Models

Model weights are third-party and are not covered by OpenAudio's licence. Each keeps its own. Some are
non-commercial, among them DF Arena 1B (synthetic voice hint) and ImageBind (part of the SAM Audio download
set). SAM Audio has its own SAM License, which forbids some uses. See [Models](./models/overview.md).

## Other parts

- Olaf audio fingerprinting (AGPL-3.0) is built into the backend image.
- Praat through Parselmouth (GPL-3.0) makes the voice measurements.
- The interface styling comes from [OpenSpeakers](https://github.com/attevon-llc/OpenSpeakers) and Cropwright
  (AGPL-3.0). Icons by Lucide (ISC). Fonts Inter and JetBrains Mono (OFL-1.1).

## Related projects

| Project | What it does | Links |
| --- | --- | --- |
| OpenTranscribe | Self-hosted transcription. OpenAudio can use it for words and timestamps. | [Docs](https://docs.opentranscribe.app), [source](https://github.com/attevon-llc/OpenTranscribe) |
| OpenSpeakers | Self-hosted speech synthesis. OpenAudio shares its interface design. | [Docs](https://attevon-llc.github.io/OpenSpeakers/), [source](https://github.com/attevon-llc/OpenSpeakers) |
| OpenProcessor | Self-hosted visual AI. | [Docs](https://davidamacey.github.io/OpenProcessor/), [source](https://github.com/davidamacey/OpenProcessor) |

## Privacy

OpenAudio runs on your machine, with no accounts and no cloud service of its own. See
[Security](./installation/security.md#privacy).
