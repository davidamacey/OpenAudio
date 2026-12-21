# Audio understanding: what to add next

Research pass, 2026-12-21. Every star count, release date, download count and licence below was read that day
from the primary source: the GitHub API (stars, last push), the Hugging Face Hub API (downloads in the last 30
days, likes, card licence, parameter count), PyPI (latest release) and the project's own README or model card.
Anything not confirmed from a primary source is marked **(unverified)**. VRAM marked "est." is parameters x 2
bytes (bf16) plus about 20%, not a measured number.

Baseline (what OpenAudio already has, from `README.md` and `docs/design/revival_plan.md` 3.2-3.5): DPDFNet
denoise, Silero VAD, pyannote community-1 diarization with overlap and WeSpeaker embeddings, CED-base sound
events (AudioSet, 527 classes), emotion2vec+, Parakeet TDT v3 / Whisper large-v3-turbo with word timestamps and
file-level language, SAM Audio separation (its store already holds CLAP and `facebook/pe-a-frame-large`),
loudness and true peak (ffmpeg `ebur128`), librosa BPM, chroma-argmax key and spectral statistics, manual labels,
identities across recordings, pgvector search.

Effort, measured against the runner seam (`app/ml/runtime.py`: `ModelRunner` plus one interface per task):

- **S**: fits an existing interface or the `features` step; output goes into existing `annotations.attrs` or
  `audio_features.spectral`; a day or two.
- **M**: new task interface, new `ModelTask` / annotation-layer enum value (frozen enums mean a migration), a new
  UI panel or a new vector table.
- **L**: new worker image or heavy runtime (vLLM, SGLang, TensorFlow, Java, Kaldi), or a large UI.

## Add next (ranked)

1. **Spectrogram view and a measurement panel** (wavesurfer.js spectrogram plugin + Parselmouth): people can finally
   *see* the sound and read pitch, formants, HNR and jitter at the cursor; it costs no GPU and every other feature
   becomes easier to check by eye. S-M.
2. **Search the library by description** ("dog barking near traffic") with LAION CLAP2 or the PE-Audio frame model
   already in the SAM store: text-to-audio and audio-to-audio search over every recording, using the pgvector
   setup that exists. M.
3. **Quality scores per recording** (Audiobox Aesthetics + Distill-MOS, optionally Brouhaha SNR/C50): a number for
   "how good is this", sortable, and a before/after proof that Clean helped. S.
4. **Caption and ask questions about a recording** (Voxtral Mini 3B fits the 12 GB card; MOSS-Audio-4B or
   MiDashengLM-7B on the A6000): a plain-language summary of what is in the audio, and a chat-style "what happens
   at 2:10?". The biggest jump in understanding, at the highest cost. L.
5. **Real music analysis** (Beat This! beats and downbeats, Essentia key and chords, audio-separator stems): replaces
   the rough librosa BPM/key with state-of-the-art beats and adds drums/bass/vocals/other stems. M.
6. **Duplicate and clip finding** (Chromaprint for near-duplicates, Olaf to find a short clip inside long
   recordings): catches re-encoded copies that the sha256 check misses. S-M.
7. **Synthetic speech warning** (Speech DF Arena 1B, SONICS for songs): a flag that a voice or song may be
   AI-generated, shown as a hint with its score; detectors are unreliable out of domain, so never as a verdict. M.
8. **Per-segment language ID** (SpeechBrain VoxLingua107 ECAPA, CPU): language per speech segment, which picks the
   right transcriber for mixed-language recordings instead of one language per file. S.

## Menu by theme (tick what you want)

Columns: Capability, what you gain and why it matters, model or library, size and where it runs, licence, effort,
evidence. "dl/30d" is Hugging Face downloads in the last 30 days; "PyPI/mo" is pypistats last month.

### A. Audio-language models: captions, questions, summaries

| | Capability | Gain and why | Model / library | Size, runs on | Licence | Effort | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [ ] | Q&A and summaries, speech-led | Ask about content, get structured summaries of up to ~40 min; LID for 8 languages | `mistralai/Voxtral-Mini-3B-2507` (transformers >= 4.54 or vLLM >= 0.10) | 4.7B params; ~9.5 GB stated on card; 3080 Ti fits | Apache-2.0 | L | 497k dl/30d, 682 likes, Mistral AI |
| [ ] | General audio Q&A, captions, timestamped answers | Speech, sound and music reasoning in one 4B model; MMAU 75.8 (self-reported, beats Qwen3-Omni 75.0) | `OpenMOSS-Team/MOSS-Audio-4B-Instruct` (PyTorch, SGLang) | ~5B params; est. 12 GB, tight on 3080 Ti, fine on A6000 | Apache-2.0 | L | 724 stars (OpenMOSS/MOSS-Audio), Sept 2026; VRAM not stated |
| [ ] | Best captions for sound and music | Leads Qwen2.5-Omni on every captioning set (FENSE, e.g. MusicCaps 59.7 vs 43.7, self-reported) | `mispeech/midashenglm-7b-0804-bf16` (transformers, `trust_remote_code`) | ~8B; est. 18 GB, A6000 | Apache-2.0 | L | Xiaomi (same team as CED-base); 453 stars, push 2026-04 |
| [ ] | Detailed low-hallucination captions | Audio-only in, caption out, clips <= 30 s | `Qwen/Qwen3-Omni-30B-A3B-Captioner` (vLLM fork) | 32B BF16; does not fit 48 GB unquantized (est.) | Apache-2.0 | L | 266 likes; 4.1k stars; vLLM path "still in PR" per card |
| [ ] | Reasoning over long audio, music | Strong on benchmarks, 10 min audio, think mode | `nvidia/audio-flamingo-3-hf`, `nvidia/music-flamingo-2601-hf` | 8B; est. 18 GB, A6000 | NVIDIA OneWay Noncommercial | L | 32.7k / 4.8k dl/30d; non-commercial |
| [ ] | Other open options | Comparison only | `Qwen/Qwen2.5-Omni-3B` (card licence "other", unverified terms), `stepfun-ai/Step-Audio-2-mini`, `moonshotai/Kimi-Audio-7B-Instruct` | 3-10B | other / Apache-2.0 / MIT | L | 103k / 3.7k / 9.4k dl/30d |

### B. Text-to-audio search and embeddings

| | Capability | Gain and why | Model / library | Size, runs on | Licence | Effort | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [ ] | Search by description; zero-shot tags; "more like this" | Find any sound across the library without a fixed class list; also powers duplicate and scene tagging | LAION CLAP2 (`laion/clap2-{xxs..large}-audioxl-s1B`, OpenCLIP >= 4.2.1) | 27M-340M; CPU ok for small, GPU <1 GB | Apache-2.0 | M | Nov 2026, paper arXiv:2611.11592 (code on HF); HEAR-17 81.9 (large); 12.7k-20.9k dl/30d |
| [ ] | Same, proven older model | 512-dim vectors (the size CLAUDE.md already plans for) | `laion/larger_clap_general` (transformers `ClapModel`) | ~190M (unverified); GPU <1 GB | Apache-2.0 | M | 566k dl/30d; LAION-AI/CLAP 2.4k stars |
| [ ] | Time-localised text match | "Where in this file is the siren?" per frame, not per file | `facebook/pe-a-frame-large` (already in SAM store) | 1.46 GB weights; GPU | Apache-2.0 | M | 11.3k dl/30d; facebookresearch/perception_models 2.4k stars |
| [ ] | Multilingual text queries | Search in non-English text | `mispeech/GLAP` | ~214M (855 MB fp32) | Apache-2.0 | M | 79 stars; Xiaomi, 2026 |
| [ ] | Music-text search | Search music by mood/genre text | `OpenMuQ/MuQ-MuLan-large` (arXiv:2501.01108) | GPU | CC-BY-NC-4.0 | M | 85k dl/30d |

### C. Speech, music and noise; language; speaker attributes

| | Capability | Gain and why | Model / library | Size, runs on | Licence | Effort | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [ ] | Speech / music / noise timeline | A coarse "what kind of audio is this" lane; derivable from CED's AudioSet scores with a class map | existing CED-base | none new | Apache-2.0 | S | already installed |
| [ ] | Same, with speaker gender | Broadcast-style segmentation | `inaSpeechSegmenter` 0.8.0 (TensorFlow) | CPU or GPU | MIT | L (TF runtime) | 923 stars, release 2025-09 |
| [ ] | Per-segment language ID | Language per segment, routes transcription, finds code-switching | `speechbrain/lang-id-voxlingua107-ecapa` (SpeechBrain 1.1.2) | ~20M (unverified); CPU | Apache-2.0 | S | 103k dl/30d, 171 likes; SpeechBrain 12k stars |
| [ ] | LID for rare languages | 126 to 4017 languages | `facebook/mms-lid-126` / `-4017` | ~1B; GPU 2-4 GB est. | CC-BY-NC-4.0 | S | 12.8k / 22k dl/30d |
| [ ] | Age and gender per speaker | Speaker metadata for search and review | `audeering/wav2vec2-large-robust-24-ft-age-gender` (6-layer variant is smaller) | 317M / 91M; CPU ok | CC-BY-NC-SA-4.0 | S | 1.77M dl/30d |
| [ ] | Gender only, permissive | Same, small | `JaesungHuh/voice-gender-classifier` | 15M; CPU | MIT | S | 36k dl/30d |
| [ ] | Arousal / valence / dominance | Continuous emotion next to emotion2vec+ categories | `audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim` | 165M; CPU ok | CC-BY-NC-SA-4.0 | S | 273k dl/30d, 178 likes |
| [ ] | Speaker count, overlap share | Already computed by pyannote; just surface it | existing | none | MIT | S | already installed |

### D. Music analysis

| | Capability | Gain and why | Model / library | Size, runs on | Licence | Effort | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [ ] | Beats and downbeats | Accurate grid without DBN post-processing; bars for editing and labels | `beat-this` 1.1.0 (CPJKU, ISMIR 2024) | 78 MB or 8 MB small; CPU or GPU | MIT (code and weights) | S | 534 stars, release 2026-04 |
| [ ] | Key, chords, tuning, loudness range | Classic DSP, no model: replaces chroma-argmax key | Essentia (`KeyExtractor`, `ChordsDetection`) | CPU | AGPL-3.0 (same as OpenAudio) | S | 3.9k stars, 96k PyPI/mo, push 2026-11 |
| [ ] | Genre, mood, instruments, danceability | Music tags beyond AudioSet | Essentia TF models (Discogs-EffNet, MAEST) | small; CPU | CC BY-NC-SA 4.0 (models) | M (TF runtime) | MTG, essentia.upf.edu/models |
| [ ] | Stems (vocals, drums, bass, other) | Better music separation than prompting SAM; karaoke, remix, analysis | `audio-separator` 0.49.1 (BS-RoFormer, MelBand-RoFormer, htdemucs) | GPU 2-6 GB est.; CPU slow | MIT (per-model weights vary) | M | 1.6k stars, release 2026-12-01; demucs 4.1.0 continues at adefossez/demucs (orig. repo archived) |
| [ ] | Notes / MIDI from audio | Melody and chords as MIDI, piano-roll lane | Spotify `basic-pitch` 0.4.0 | <20 MB; CPU | Apache-2.0 | S | 6.3k stars, 490k PyPI/mo; last release 2024-08 |
| [ ] | Multi-instrument transcription | Full-band MIDI | YourMT3 / magenta `mt3` | GPU | GPL-3.0 / Apache-2.0 | L | 264 / 1.8k stars; MT3 is JAX |
| [ ] | Song sections (intro, verse, chorus) | Structure lane | SongFormer (ASLP-lab), or `allin1` | GPU | unverified (no SPDX) / MIT | M | 206 stars 2026-05 / allin1 last release 2023-10 (stale) |

### E. Quality scoring and restoration

| | Capability | Gain and why | Model / library | Size, runs on | Licence | Effort | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [ ] | Quality for any audio (4 axes) | Production quality, complexity, enjoyment, usefulness for speech, music and sound; sort the library | `facebook/audiobox-aesthetics` (pip `audiobox_aesthetics`) | 104M; CPU ok | CC-BY-4.0 | S | 483k dl/30d, 72k PyPI/mo, Meta |
| [ ] | Speech MOS (1-5) | Fast speech-quality score; before/after for Clean | `distillmos` 0.9.1 (Microsoft, ICASSP 2025, arXiv:2502.05356) | small; CPU | MIT | S | 58 stars, push 2026-09 |
| [ ] | Speech MOS, alternatives | DNSMOS P.835 (signal, background, overall) ONNX; UTMOSv2 for naturalness | microsoft/DNS-Challenge; sarulab-speech/UTMOSv2 | CPU / GPU | CC-BY-4.0 repo / MIT | S | 1.5k / 385 stars |
| [ ] | Metric toolkit | 60+ reference and no-reference metrics in one place, for evaluation | `wavlab-speech/versa` | varies | Apache-2.0 | M | 448 stars, push 2026-12-15 |
| [ ] | Bandwidth extension to 48 kHz | Restore phone or low-rate audio | ClearerVoice-Studio `MossFormer2_SR_48K` (pip `clearvoice`); AP-BWE | GPU | Apache-2.0 / MIT | M | 4.7k / 212 stars |
| [ ] | Dereverberation | Remove room echo (DSP or model) | `nara_wpe` (WPE, CPU); `anvuew/dereverb_bs_roformer` via audio-separator | CPU / GPU | MIT / GPL-3.0 | S-M | 579 stars; 1.7k dl/30d |
| [ ] | Declipping, general restoration | Fix clipped, band-limited, noisy speech in one pass | VoiceFixer; resemble-enhance | GPU | MIT | M | 1.4k / 2.5k stars, both unmaintained since 2023-24; no maintained dedicated declipper found |
| [ ] | Target speaker extraction | Keep one known voice from a mix using a reference clip | ClearerVoice-Studio | GPU | Apache-2.0 | M | 8 kHz audio-only model per README |

### F. Measurement and DSP (no ML or light ML)

| | Capability | Gain and why | Model / library | Size, runs on | Licence | Effort | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [ ] | Spectrogram view | See frequency content under the waveform; the basic tool of audio understanding | wavesurfer.js Spectrogram plugin (frontend already uses WaveSurfer) | browser | BSD-3-Clause | S | 10.5k stars, push today |
| [ ] | Pitch, formants, HNR, jitter, shimmer | Voice measurements at the cursor or per segment | `praat-parselmouth` 0.4.7 (Praat in Python) | CPU | GPL-3.0 | S | 1.3k stars, 1.29M PyPI/mo |
| [ ] | Fast neural pitch | Robust F0 for music and speech | `pesto-pitch` (Sony CSL); `torchcrepe` | tiny; CPU | LGPL-3.0 / MIT | S | 312 / 528 stars |
| [ ] | Frame-level SNR and C50 (room clarity) | Blind SNR and reverberation estimate with VAD | `pyannote/brouhaha` (gated) + brouhaha-vad | small; CPU or GPU | MIT code, OpenRAIL weights | S-M | 199 stars, 21k dl/30d; pyannote 4.x compatibility (unverified) |
| [ ] | Simple SNR | WADA-SNR or speech-vs-non-speech power from existing VAD; ~30 lines of numpy | classic algorithm | CPU | n/a | S | no maintained package verified |
| [ ] | RT60 from an impulse response | Room reverb time when a clap or sweep is recorded | `pyroomacoustics.experimental.measure_rt60` | CPU | MIT | S | 2k stars, release 2026-12-20; blind RT60 from speech: no maintained tool verified |
| [ ] | Feature sets (eGeMAPS) | Standard 88 paralinguistic features for research export | openSMILE 2.6.0 | CPU | openSMILE licence (custom) | S | 868 stars |

### G. Words: alignment and keyword spotting

| | Capability | Gain and why | Model / library | Size, runs on | Licence | Effort | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [ ] | Keyword search in transcripts | Find every "invoice" across recordings, jump to it | Postgres trigram over `transcript_words` | none | n/a | S | uses existing schema |
| [ ] | Align a known script to audio | Word times for any text (lyrics, scripts, corrected transcripts); acoustic search for words ASR missed | `ctc-forced-aligner` 1.0.2 (MMS-based) | ~1B GPU or CPU | BSD-2-Clause (MMS weights CC-BY-NC) | M | 591 stars, push 2026-12-13, 10k PyPI/mo |
| [ ] | Phoneme-level TextGrid | Phonetics-grade alignment | Montreal Forced Aligner 3.4.5 | CPU (Kaldi, conda) | MIT | L | 1.9k stars, release 2026-11 |

### H. Fingerprinting and duplicates

| | Capability | Gain and why | Model / library | Size, runs on | Licence | Effort | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [ ] | Near-duplicate files | Same audio re-encoded or trimmed; sha256 only catches byte-identical | Chromaprint `fpcalc` + `pyacoustid` (local compare only, no AcoustID lookup) | CPU | LGPL-2.1 (MIT own code) / MIT | S | 1.5k / 416 stars, both active 2026 |
| [ ] | Find a clip inside long recordings | "Where else does this jingle or ad play?" | Olaf (C, Python bindings); Panako (Java, pitch/tempo-robust) | CPU | AGPL-3.0 | M / L | 431 / 282 stars, push 2026-12 |
| [ ] | Semantic duplicates | Similar but not identical sounds | CLAP vectors (B) in pgvector | — | — | S after B | — |

### I. Bioacoustics, scenes, anomalies

| | Capability | Gain and why | Model / library | Size, runs on | Licence | Effort | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [ ] | Bird and wildlife species | 11,725 classes (9,788 birds) with BirdNET 3.0; can also run Perch v2 (14,795 classes) | `birdnet` 1.8.0 / BirdNET-Analyzer 3.0.0 | ~350 MB; CPU | MIT code; Apache-2.0 BirdNET 3.0 models (2.4 was CC BY-NC-SA) | S | 1.8k stars, releases 2026-12-02 and 12-20, Cornell / Chemnitz |
| [ ] | Few-shot custom detectors | Label a few examples, search a big archive (Perch 2.0, arXiv:2508.04665) | `perch-hoplite` 1.0.2 + Perch v2 | CPU or GPU | Apache-2.0 code; Perch v2 weights licence on Kaggle page (unverified) | M | Google DeepMind; 419 / 136 stars, active 2026-12 |
| [ ] | Acoustic scene (street, office, park) | One line describing the setting | CLAP zero-shot prompts (B) or CED class map | — | Apache-2.0 | S after B | no maintained scene-specific model verified |
| [ ] | Anomaly detection | Flag unusual moments against "normal" recordings (machines, monitoring) | DCASE Task 2 method: k-NN distance on CED/Dasheng/CLAP window embeddings | GPU for embeddings | Apache-2.0 | M | nttcslab DCASE baseline 107 stars; no single standard library |

### J. Synthetic audio and forensics

| | Capability | Gain and why | Model / library | Size, runs on | Licence | Effort | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [ ] | Synthetic speech score | Hint that a voice may be TTS or cloned | `Speech-Arena-2025/DF_Arena_1B_V_1` (transformers pipeline, `trust_remote_code`) | ~1B; GPU est. 3 GB | Non-commercial (LICENSE.txt) | M | Idiap; avg EER 5.9%, but 17.3% on ASVspoof 2024 and 22.2% on ADD 2022; leaderboard paper arXiv:2509.02859 |
| [ ] | Same, permissive (weaker evidence) | As above | `garystafford/wav2vec2-deepfake-voice-detector`, `mo-thecreator/Deepfake-audio-detection` | 315M / 95M | Apache-2.0 | M | 14.8k / 16.8k dl/30d; no arena results checked (unverified quality) |
| [ ] | AI-generated song detection | Flag Suno/Udio-style songs | SONICS SpecTTTra (arXiv:2408.14080) | small; GPU | MIT (model card) | M | 24.5k dl/30d; repo 65 stars |
| [ ] | ENF (mains hum) extraction | Date or check continuity of a recording against grid-frequency logs | `libhum` | CPU (optional CUDA) | LGPL-3.0 | M | 24 stars, last push 2025-01 (small, unverified maturity); needs reference grid data |
| [ ] | Edit / splice detection | Find cuts in a recording | none found maintained; ENF discontinuities and spectral/codec breaks are the research approaches | — | — | L | **(unverified)**: no reputable open tool found |

## Notes

- Non-commercial licences (CC-BY-NC, NVIDIA OneWay, DF Arena, MMS, audeering, Essentia models, MuQ) are listed for
  the owner's decision; permissive alternatives are given where one exists.
- Heavy runtimes (vLLM or SGLang for ALMs, TensorFlow for Essentia models and inaSpeechSegmenter, Java for Panako,
  Kaldi for MFA) would each need their own worker image under 3.6 of the revival plan.
- torchaudio is in maintenance mode since 2.8; whether `pipelines.SQUIM_*` still ships in 2.11 is **(unverified)**,
  so Distill-MOS and DNSMOS are listed instead.
- Download counts for several PyPI packages were rate-limited on pypistats and are left out rather than guessed.
