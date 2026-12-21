# pyannote speaker-diarization-community-1

Splits a recording by speaker, including overlapped speech, and returns one 256-dim embedding per speaker.
The pipeline carries its own segmentation, embedding and PLDA weights. Takes 16 kHz mono audio; loaded with
`pyannote.audio` 4.

Gated: accept the conditions on the model page and set `HF_TOKEN` for the download. Loading from the store
needs no token.
