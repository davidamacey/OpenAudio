# DF Arena 1B (antispoofing)

Hints whether a voice is synthetic: an XLS-R 1B front end with a Conformer head, 1.15 B parameters. Loaded
with `transformers` and `trust_remote_code=True`, so the model code is pinned to the revision above and is
reviewed before the pin changes. Its `backbone.py` reads the configuration of `facebook/wav2vec2-xls-r-1b`
(entry `wav2vec2-xls-r-1b-config`). Takes 16 kHz audio; its feature extractor repeats or cuts every input to
64,600 samples (about 4 s), so a longer window is only scored on its start. Class 0 is `spoof`.

Non-commercial licence; commercial use needs a separate one. The card reports equal error rates of 1.1 to
4.7 % on ASVspoof 2019 and 2021 and 17.3 % on ASVspoof 2024, so a score is a hint and not proof.
