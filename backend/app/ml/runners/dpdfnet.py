"""DPDFNet speech enhancement (Ceva, `dpdfnet` 0.6.0, ONNX on CPU), 48 kHz high-resolution model.

Uses the package's own `StreamEnhancer` (stateful chunk-by-chunk processing, dpdfnet/stream.py) so a
long file never sits in memory. Audio is resampled to 48 kHz with one soxr stream per channel, cut into
pieces that are enhanced in parallel, and `strength` mixes the enhanced signal with the input.
https://huggingface.co/Ceva-IP/DPDFNet, https://pypi.org/project/dpdfnet/0.6.0/
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
import soxr

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.runners._common import MissingModel, file_revision
from app.sound.audio import BLOCK_FRAMES

# The smaller 48 kHz model: over twice as fast as dpdfnet8 and it kept more of the speech on our samples.
MODEL = "dpdfnet2_48khz_hr"
MODEL_FILE = f"{MODEL}.onnx"
MODEL_SR = 48000
# The streaming path answers this many samples late (four 10 ms hops, measured against the input).
DELAY = 1920
# Long files are cut into pieces that run in parallel; each starts with a lead-in so the model settles.
CORE = 30 * MODEL_SR
CONTEXT = 2 * MODEL_SR
WORKERS = 8


class DpdfnetEnhancer:
    key = f"Ceva-IP/DPDFNet:{MODEL}"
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

        # Name the model: the default is the 16 kHz one, whatever file is passed.
        return StreamEnhancer(model=MODEL, onnx_path=self.path)

    def _process(self, piece: np.ndarray, skip: int, keep: int) -> np.ndarray:
        """Denoise one piece with its own model state; drop the lead-in and the model's delay."""
        enhancer = self._enhancer()
        late = enhancer.process(piece)
        tail = enhancer.process(np.zeros(DELAY, np.float32))  # push out what it still holds
        out = np.concatenate([late, tail])[DELAY + skip : DELAY + skip + keep]
        return np.pad(out, (0, keep - out.size))

    def _pieces(self, src: Path, channel: int) -> Iterator[tuple[np.ndarray, int, int]]:
        """One channel at the model rate, as (lead-in + core, lead-in length, core length)."""
        with sf.SoundFile(str(src)) as snd:
            up = soxr.ResampleStream(int(snd.samplerate), MODEL_SR, 1, dtype="float32")
            held = np.zeros(0, np.float32)
            lead = np.zeros(0, np.float32)
            while True:
                block = snd.read(BLOCK_FRAMES, dtype="float32", always_2d=True)
                last = snd.tell() >= snd.frames
                held = np.concatenate([held, up.resample_chunk(block[:, channel], last=last)])
                while held.size >= CORE or (last and held.size):
                    core, held = held[:CORE], held[CORE:]
                    yield np.concatenate([lead, core]), lead.size, core.size
                    lead = np.concatenate([lead, core])[-CONTEXT:]
                if last:
                    return

    def _enhanced(self, src: Path, channel: int, pool: ThreadPoolExecutor) -> Iterator[np.ndarray]:
        """Enhanced cores in order, with a bounded number of pieces in flight."""
        pending: deque[Future[np.ndarray]] = deque()
        for piece, skip, keep in self._pieces(src, channel):
            pending.append(pool.submit(self._process, piece, skip, keep))
            if len(pending) >= 2 * WORKERS:
                yield pending.popleft().result()
        while pending:
            yield pending.popleft().result()

    def enhance_file(
        self, src: Path, dest: Path, *, strength: float, progress: Callable[[float], None]
    ) -> None:
        self.load()
        info = sf.info(str(src))
        sr, channels, total = int(info.samplerate), int(info.channels), int(info.frames)
        with (
            ThreadPoolExecutor(WORKERS) as pool,
            sf.SoundFile(str(src)) as dry,
            sf.SoundFile(str(dest), "w", sr, channels, subtype="PCM_24", format="FLAC") as out,
        ):
            streams = [self._enhanced(src, c, pool) for c in range(channels)]
            down = [soxr.ResampleStream(MODEL_SR, sr, 1, dtype="float32") for _ in range(channels)]
            wet = [np.zeros(0, np.float32) for _ in range(channels)]
            done = 0
            finished = False
            while done < total:
                for c in range(channels):
                    core = next(streams[c], None)
                    finished = core is None
                    piece = np.zeros(0, np.float32) if core is None else core
                    wet[c] = np.concatenate([wet[c], down[c].resample_chunk(piece, last=finished)])
                n = min(min(w.size for w in wet), total - done)
                if finished:
                    n = total - done
                    wet = [np.pad(w, (0, max(0, n - w.size))) for w in wet]
                if not n:
                    continue
                original = dry.read(n, dtype="float32", always_2d=True)
                enhanced = np.stack([w[:n] for w in wet], axis=1)
                out.write(np.clip(strength * enhanced + (1 - strength) * original, -1.0, 1.0))
                wet = [w[n:] for w in wet]
                done += n
                progress(done / total)
