---
sidebar_position: 2
---

# Adding audio

You can upload files, import from a URL or record with the microphone.

## Upload

Press **Upload** on the Library page. Drag files into the **Add audio** dialog or choose them. Audio and video
files work, for example WAV, FLAC, MP3, Ogg, Opus, M4A, AAC, MP4, MKV, WebM and MOV. For a video, the first
audio stream is used.

The full list of containers OpenAudio reads: WAV, W64, AIFF, AU, CAF, FLAC, MP3, AAC, AC-3, E-AC-3, AMR, APE,
WavPack, Ogg (Vorbis, Opus, FLAC), Matroska and WebM, MP4, M4A and MOV, MPEG program and transport streams, AVI,
ASF and WMA, and FLV. Anything else, such as playlists (M3U8, MPD), MXF, DSF or tracker modules, is refused as
not audio: convert it to WAV or FLAC first. A file is never read as a playlist, so an upload cannot pull in
other files.

In the dialog you can also:

- pick a collection to add the files to;
- tick or untick **Analyze after upload**.

Files are uploaded one at a time.

> Screenshot pending: the Add audio dialog.

## Import from a URL

In the same dialog, paste an address under **Or import from a URL**. The server downloads it in a job, and the
recording appears in the library when the download ends.

- Only `http` and `https` addresses work.
- Only public addresses are allowed. An address on a private network is refused.
- The download is limited to `MAX_UPLOAD_MB` and to one hour.

## Record with the microphone

Press **Record**, then record, stop, listen, give it a name and press **Add to library**.

Browsers allow the microphone only over HTTPS or on `localhost`.

> Screenshot pending: the Record audio dialog.

## What happens to a new file

1. The server checks the file and its length.
2. It converts the audio to FLAC, which the app plays and analyses, and computes the waveform.
3. It keeps your original file untouched.
4. It indexes the audio for [duplicate detection](./clips-and-duplicates.md).
5. It runs the analysis steps of your [settings](../configuration/app-settings.md), unless you turned that off.

Uploading the same file again does not make a second copy. The existing recording is linked, for example into the
collection you picked.

## Limits

| Limit | Setting | Default |
| --- | --- | --- |
| File size | `MAX_UPLOAD_MB` | 2048 MB |
| Length | `MAX_AUDIO_SECONDS` | 14400 s (4 hours) |
