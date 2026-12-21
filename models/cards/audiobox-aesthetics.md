# Audiobox Aesthetics

Scores any audio on four axes: production quality (PQ), production complexity (PC), content enjoyment (CE)
and content usefulness (CU). Loaded by the `audiobox_aesthetics` package through `from_pretrained`, which reads
`config.json` and `model.safetensors`; the repository's `checkpoint.pt` (the same weights as a pickle) is not
fetched. The scores are a model's taste learnt from annotators, useful to compare a recording before and after
cleaning rather than as an absolute grade. Paper: arXiv:2502.05139.
