# VoxLingua107 ECAPA-TDNN

Names the language of a span of speech, one of 107, for the language lane and for choosing a transcriber.
Takes 16 kHz mono audio. Loaded with SpeechBrain's `EncoderClassifier`; `hyperparams.yaml` names the three
files by this repository id, so it resolves in the offline Hugging Face cache. SpeechBrain's `savedir` holds
links and goes under `SCRATCH_DIR`, not into the store. The card reports 93.3 % accuracy on the VoxLingua107
development set, which is YouTube speech; short, noisy or accented spans are less reliable.
