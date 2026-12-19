---
paths:
  - "backend/app/ml/**/*.py"
  - "backend/workers/sam_tasks.py"
  - "backend/Dockerfile.sam"
---

# SAM Audio lite mode and VRAM (backend/app/ml/models/sam_audio.py)

Standard SAM Audio needs about 11 GB VRAM. Lite mode (default, `use_lite=True`) cuts that to 4-5 GB so
6 GB GPUs work. `SAMAudioWrapper(model_size="base", use_lite=False, use_float32=True)` is the
high-quality path. Credit: NilanEkanayake, facebookresearch/sam-audio issue #24.

What lite mode does (read the file for the code):
1. Deletes `vision_encoder` (about 4 GB) after saving `vision_encoder.dim` to `_vision_encoder_dim`.
2. Must replace `_get_video_features` with a dummy returning `audio_features.new_zeros(B, dim, T)`:
   without it the model crashes once the vision encoder is gone.
3. Deletes `visual_ranker`, `text_ranker`, `span_predictor`, `span_predictor_transform`.
4. Casts to bfloat16 and chunks long audio into 25 s segments to avoid OOM.
5. Runtime: `torch.inference_mode()`, autocast, `predict_spans=False`, `reranking_candidates=1`,
   `del batch, result; torch.cuda.empty_cache()` after each chunk.

Approximate VRAM: SAM base 11 -> 5 GB, SAM small 8 -> 3.5 GB, PyAnnote v4 2 GB, Demucs 4 GB,
YAMNet <1 GB, CLAP 1.5 GB.

`backend/app/ml/registry.py` (`model_registry`) tracks VRAM per model, auto-unloads low-priority models
and caches with dtype-aware keys: get models through it (`model_registry.get("sam_audio_base")`).

GPU workers run `--concurrency=1 --pool=solo` (see `docker-compose.yml`) with prefetch multiplier 1.
