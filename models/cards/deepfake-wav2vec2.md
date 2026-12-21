# wav2vec2 deepfake voice detector

The Apache-2.0 fallback for DF Arena: a wav2vec2 classifier (class 0 real, class 1 generated) tuned on clips of
2.5 to 13 s at 16 kHz. Its real speech comes from 14 videos and its synthetic speech from six text-to-speech
services, so it says little about other voices; unmeasured in OpenAudio. Fetched only with
`--only deepfake-wav2vec2`.
