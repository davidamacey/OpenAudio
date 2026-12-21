# CLAP2-L (LAION-Audio-XL)

Puts audio and English text in one 960-dimension space, so a recording can be found by describing a sound.
Loaded with `open_clip_torch` (`hf-hub:laion/clap2-large-audioxl-s1B`); 340 M parameters, mono audio resampled
to 32 kHz by the model's own preprocessing. Trained on clips of at most 30 s; longer ones are not evaluated.
Queries are English only and the tokenizer is case sensitive: write captions in sentence case ("A dog
barks."). Speech and music are better covered than rare sound events. Paper: arXiv:2611.11592.
