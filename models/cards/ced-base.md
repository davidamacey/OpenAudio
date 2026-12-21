# CED base

Tags sound events with the AudioSet classes. A vision transformer (86 M parameters) with mAP 50.0 on
AudioSet-2M according to its card; the smaller CED variants score 48.1 to 49.6. Takes 16 kHz audio and
accepts clips shorter than 10 s.

Loaded with `transformers` and `trust_remote_code=True`: the model code is part of the repository, so it is
pinned to the revision above and reviewed before the pin changes. Class names come from `config.id2label`.
