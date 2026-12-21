"""DPDFNet speech enhancement (Ceva, `dpdfnet` 0.6.0, ONNX on CPU), 48 kHz high-resolution model.

Uses the package's own `StreamEnhancer` (stateful chunk-by-chunk processing, dpdfnet/stream.py) so a
long file never sits in memory. Audio is resampled to 48 kHz with soxr streams (not per-chunk), one
enhancer per channel; `strength` mixes the enhanced signal with the input.
https://huggingface.co/Ceva-IP/DPDFNet, https://pypi.org/project/dpdfnet/0.6.0/
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
import soxr

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.runners._common import MissingModel, file_revision
from app.sound.audio import BLOCK_FRAMES

MODEL_FILE = "dpdfnet8_48khz_hr.onnx"
MODEL_SR = 48000


class DpdfnetEnhancer:
    key = "Ceva-IP/DPDFNet:dpdfnet8_48khz_hr"
    task = ModelTask.enhance
    licence = "Apache-2.0"
    vram_gb = 0.0

    def __init__(self, settings: Settings) -> None:
        self.path = settings.dpdfnet_dir / MODEL_FILE

    @property
    def revision(self) -> str:
        return file_revision(self.path)

    def load(self) -> None:
        if not self.path.is_file():
            raise MissingModel(f"DPDFNet model not found at {self.path} (DPDFNET_DIR)")

    def unload(self) -> None:
        return None

    def _enhancer(self) -> Any:
        from dpdfnet import StreamEnhancer

        return StreamEnhancer(onnx_path=self.path)

    def enhance_file(
        self, src: Path, dest: Path, *, strength: float, progress: Callable[[float], None]
    ) -> None:
        self.load()
        with sf.SoundFile(str(src)) as snd:
            sr, channels, total = int(snd.samplerate), int(snd.channels), int(snd.frames)
            enhancers = [self._enhancer() for _ in range(channels)]
            up = [soxr.ResampleStream(sr, MODEL_SR, 1, dtype="float32") for _ in range(channels)]
            down = [soxr.ResampleStream(MODEL_SR, sr, 1, dtype="float32") for _ in range(channels)]
            dry = [np.zeros(0, np.float32) for _ in range(channels)]
            wet = [np.zeros(0, np.float32) for _ in range(channels)]
            done = 0
            with sf.SoundFile(str(dest), "w", sr, channels, subtype="PCM_24", format="FLAC") as out:
                for block in snd.blocks(blocksize=BLOCK_FRAMES, dtype="float32", always_2d=True):
                    done += block.shape[0]
                    last = done >= total
                    for c in range(channels):
                        y48 = enhancers[c].process(up[c].resample_chunk(block[:, c], last=last))
                        if last:
                            # Push silence through so the enhancer releases the tail it buffers.
                            tail = enhancers[c].process(np.zeros(MODEL_SR // 10, np.float32))
                            y48 = np.concatenate([y48, tail])
                        wet[c] = np.concatenate([wet[c], down[c].resample_chunk(y48, last=last)])
                        dry[c] = np.concatenate([dry[c], block[:, c]])
                    n = min(min(w.size for w in wet), min(d.size for d in dry))
                    if last:
                        n = min(d.size for d in dry)
                        wet = [np.pad(w, (0, max(0, n - w.size))) for w in wet]
                    if n:
                        mixed = np.stack(
                            [
                                strength * wet[c][:n] + (1 - strength) * dry[c][:n]
                                for c in range(channels)
                            ],
                            axis=1,
                        )
                        out.write(np.clip(mixed, -1.0, 1.0))
                        dry = [d[n:] for d in dry]
                        wet = [w[n:] for w in wet]
                    progress(done / max(1, total))
