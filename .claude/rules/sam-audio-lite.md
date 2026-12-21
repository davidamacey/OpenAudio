---
paths:
  - "backend/app/ml/**/*.py"
---

# SAM Audio runs in lite mode (backend/app/ml/runners/sam.py)

- `make_lite` drops the vision encoder (about 4 GB) and must replace `_get_video_features` with zeros, or the
  model crashes. The rankers and span predictor are turned off.
- `model.device` is a method: move processor batches with `cuda_device()`.
- perception_models imports `xformers.ops`, which needs `mslk` from the PyTorch index (PyPI has an empty 0.0.0).
