# OpenAudio: Market Research & Competitive Analysis

Last updated: February 2026.

> Note (2026-12-22): this predates OpenAudio 0.2.0 and describes the old design (accounts, MinIO, other
> models, the plugin routes). For what the app does now, see the [README](../README.md) and the
> [changelog](../CHANGELOG.md).

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Name Conflict Analysis](#2-name-conflict-analysis)
3. [Current OpenAudio Capabilities](#3-current-openaudio-capabilities)
4. [Competitive Landscape](#4-competitive-landscape)
5. [Feature Comparison Matrix](#5-feature-comparison-matrix)
6. [Audio ML Model Catalog](#6-audio-ml-model-catalog)
7. [Gap Analysis](#7-gap-analysis)
8. [OpenTranscribe Plugin Architecture](#8-opentranscribe-plugin-architecture)
9. [Recommendations & Roadmap](#9-recommendations--roadmap)

---

## 1. Executive Summary

OpenAudio aims to be **"the Open WebUI for audio processing"** — a self-hosted, AI-powered platform where users can upload one or more audio files and process them with state-of-the-art ML models for speaker identification, sound event detection, source separation, audio enhancement, and intelligent extraction/export.

**What makes OpenAudio unique:** No existing open-source project combines all of these capabilities in a single self-hosted platform with a web UI:

- Multi-file audio analysis with temporal alignment
- Cross-recording speaker tracking via embedding clustering
- Sound event detection (521+ audio classes)
- Text-prompted audio source separation (SAM Audio)
- Multi-track waveform editor in the browser
- Vector search for speaker and audio embeddings (OpenSearch)
- Export by region, speaker, or event type
- Database storage for efficient querying of current and past analyses

The closest analogy is how [Open WebUI](https://github.com/open-webui/open-webui) democratized access to LLMs — OpenAudio aims to do the same for audio ML models.

---

## 2. Name Conflict Analysis

### 2.1 Known Entities Using "OpenAudio"

The "OpenAudio" name has **significant existing usage** across multiple domains:

| Entity | URL | Type | Risk Level |
| -------- | ----- | ------ | ------------ |
| **Hanabi AI / Fish Audio** | [openaudio.com](https://openaudio.com/) | AI company — "OpenAudio S1" TTS model (4B params, #1 on TTS-Arena2). Owns the .com domain. Scaled to $5M ARR. | **Critical** |
| **Open Audio Protocol (Audius)** | [github.com/openaudio](https://github.com/openaudio) | GitHub org for Audius decentralized music platform. $AUDIO token. | **High** |
| **webprofusion/OpenAudio** | [github.com/webprofusion/OpenAudio](https://github.com/webprofusion/OpenAudio) | Most-starred GitHub repo with this name — curated list of open-source audio software. | **High** |
| **OpenAudio Home** | [openaudiohome.com](https://www.openaudiohome.com/) | Hardware company with 54 patents (digital cinema, immersive audio). HOLOSOUND technology. | **Medium** |
| **Bose "OpenAudio"** | [bose.com](https://www.bose.com/stories/what-are-open-ear-headphones) | Trademarked product technology for open-ear earbuds. | **Medium** |
| **OpenAudio Siren** | [linsoul.com](https://www.linsoul.com/products/openaudio-siren) | IEM (in-ear monitor) brand. | **Low** |
| **open-audio (npm)** | [@open-audio-stack/core](https://www.npmjs.com/package/@open-audio-stack/core) | Audio plugin management (DAW VST). Active. | **Low** |
| **Open Audio Server** | [npm](https://libraries.io/npm/@openaudioserver%2Fopen-audio-server) | Self-hosted music streaming server. | **Low** |

### 2.2 Namespace Availability

| Platform | Available? | Notes |
| ---------- | ----------- | ------- |
| PyPI (`openaudio`) | Yes | Not yet claimed |
| npm (`openaudio`) | Unclear | `ng-openaudio` exists (abandoned) |
| Docker Hub (`openaudio`) | Partially | `openaudio/go-openaudio` exists (Audius) |
| GitHub (`openaudio`) | **No** | Taken by Audius org |
| Domain (`openaudio.com`) | **No** | Owned by Hanabi AI |
| Domain (`openaudio.io`) | **No** | Redirects to openaudiohome.com |
| Domain (`openaudio.org`) | **No** | Redirects to Audius docs |

### 2.3 Risk Assessment

The most concerning conflict is with **Hanabi AI / Fish Audio**, which:

- Owns openaudio.com
- Has a well-funded AI product called "OpenAudio S1"
- Is growing rapidly in the AI audio space
- Could cause user confusion since both projects involve AI + audio processing

### 2.4 Alternative Name Suggestions

If a rename is considered, here are available alternatives that convey the same concept:

| Name | Domain Available | GitHub Available | Pros | Cons |
| ------ | ----------------- | ----------------- | ------ | ------ |
| **SoundForge OSS** | Likely (soundforge taken by MAGIX) | Check | Recognizable "forge" metaphor | MAGIX SoundForge exists (commercial) |
| **AudioBench** | Check | Check | "Workbench" metaphor, clear purpose | Generic |
| **HearSpace** | Likely | Likely | Unique, memorable | Abstract |
| **AudioLens** | Likely | Likely | "Lens" = analysis/inspection | Could imply read-only |
| **SoundScope** | Check | Check | Scientific, analysis-focused | Might exist in hardware |
| **AudioPlex** | Likely | Likely | "Plex" for media (like Plex), "complex processing" | Plex association |
| **WaveDesk** | Likely | Likely | Waveform + workspace | Could be confused with waveform editors |
| **SonicLab** | Check | Check | Lab = experimentation, analysis | Sonic Visualiser exists |
| **AudioForge** | Check | Check | "Forge" = processing/creating | Generic |
| **OpenSonic** | Check | Check | Keeps "Open" prefix, distinct from "OpenAudio" | Sonic the Hedgehog? |

**Recommendation:** The current name works for now since the GitHub repo `davidamacey/OpenAudio` is distinct, and the project is self-hosted (not competing for the same .com users). However, if the project grows significantly, a rename should be considered to avoid confusion with Hanabi AI's "OpenAudio S1" brand.

---

## 3. Current OpenAudio Capabilities

### 3.1 Integrated Models

| Model | Category | Version | VRAM | License | Notes |
| ------- | ---------- | --------- | ------ | --------- | ------- |
| **PyAnnote v4** | Speaker Diarization | community-1 | ~2 GB | MIT / CC-BY-4.0 | Overlap detection, WeSpeaker embeddings |
| **SAM Audio** | Source Separation | Base/Small | 5 GB (lite) / 11 GB | Research | Text-prompted separation, lite mode optimization |
| **Demucs** | Stem Separation | v4 (htdemucs) | ~4 GB | MIT | Drums/bass/vocals/other; 6-source model available |
| **YAMNet** | Event Detection | — | <1 GB | Apache 2.0 | 521 AudioSet classes, MobileNet architecture |
| **CLAP** | Audio Embeddings | LAION | ~1.5 GB | Open | 512-dim vectors, text-audio retrieval |
| **DeepFilterNet** | Enhancement | v3 | <1 GB (CPU) | Open | 48kHz noise suppression, <20ms latency |
| **Essentia** | Feature Extraction | — | CPU only | AGPL v3 | Spectral/temporal/tonal descriptors |
| **WeSpeaker** | Speaker Embeddings | — | <1 GB | Apache 2.0 | 256-dim vectors for speaker clustering |

### 3.2 Platform Features

- **Collections** — Group related audio files for batch processing
- **Multi-track waveform editor** — Synchronized playback, alignment controls
- **Cross-file speaker clustering** — Match speakers across recordings via OpenSearch knn_vector
- **Sound event timeline** — Visual markers for 521 detected event classes
- **Region selection & export** — Extract by time region, speaker, or event type
- **Celery task queue** — GPU/CPU/embedding queue routing with VRAM management
- **Model registry** — Automatic VRAM tracking, model caching, auto-unloading
- **SAM Audio Lite Mode** — 55% VRAM reduction for 6GB GPUs (RTX 3060/4060)

---

## 4. Competitive Landscape

### 4.1 Open-Source Audio Processing Platforms

These are the projects most directly comparable to OpenAudio's goals:

#### ClearerVoice-Studio (ModelScope / Alibaba)

- **URL:** [github.com/modelscope/ClearerVoice-Studio](https://github.com/modelscope/ClearerVoice-Studio)
- **Stars:** 2,800+
- **Description:** AI speech processing toolkit with SOTA models for enhancement, separation, and super-resolution.
- **Models:** FRCRN, MossFormer, MossFormer2
- **Strengths:** Strong enhancement models, Gradio demos, active development
- **Weaknesses:** No diarization, no event detection, no multi-track editor, no web platform
- **Overlap with OpenAudio:** Enhancement, separation
- **License:** Open source

#### audio-webui (gitmylo)

- **URL:** [github.com/gitmylo/audio-webui](https://github.com/gitmylo/audio-webui)
- **Description:** Web UI for audio neural networks — closest in spirit to "Open WebUI for audio."
- **Features:** TTS (Bark), voice cloning, audio generation
- **Strengths:** Web-based, multiple model support
- **Weaknesses:** Focused on generation not analysis, limited models, less actively maintained
- **Overlap with OpenAudio:** Web UI concept for audio AI
- **License:** Open source

#### Moseca

- **URL:** [github.com/fabiogra/moseca](https://github.com/fabiogra/moseca)
- **Description:** Streamlit web app for source separation and YouTube karaoke.
- **Strengths:** Simple Docker deployment, good UX for separation
- **Weaknesses:** Single-purpose (separation only), no analysis pipeline
- **Overlap with OpenAudio:** Source separation with web UI

#### Voice Separator (Demucs)

- **URL:** [github.com/paladini/voice-separator-demucs](https://github.com/paladini/voice-separator-demucs)
- **Description:** Docker-ready web app wrapping Demucs for stem separation.
- **Strengths:** Single `docker run` deployment
- **Weaknesses:** Only Demucs separation, no other processing
- **Overlap with OpenAudio:** Dockerized audio separation

#### Waveform Playlist

- **URL:** [github.com/naomiaro/waveform-playlist](https://github.com/naomiaro/waveform-playlist)
- **Description:** Multi-track web audio editor with canvas waveform preview.
- **Features:** Cues, fades, track shifting, recording, WAV export, Tone.js effects
- **Strengths:** Mature multi-track web editor, good reference for UI patterns
- **Weaknesses:** No ML integration, editor only
- **Overlap with OpenAudio:** Multi-track waveform UI

### 4.2 ML Toolkits & Frameworks

These are comprehensive ML libraries, not end-user platforms. They provide the building blocks that platforms like OpenAudio integrate.

#### SpeechBrain

- **URL:** [github.com/speechbrain/speechbrain](https://github.com/speechbrain/speechbrain)
- **Version:** 1.0 (Jan 2024)
- **Description:** General-purpose PyTorch speech toolkit for conversational AI.
- **Features:** ASR, TTS, speaker recognition, enhancement, separation, spoken language understanding, LLM integration, continual learning
- **Models:** 200+ recipes, 100+ models on HuggingFace
- **License:** Apache 2.0
- **Relevance:** Excellent source of pre-trained models. ECAPA-TDNN for speaker embeddings, SepFormer for separation.

#### NVIDIA NeMo

- **URL:** [github.com/NVIDIA-NeMo/NeMo](https://github.com/NVIDIA-NeMo/NeMo)
- **Description:** Scalable generative AI framework, pivoting to speech-focused (Dec 2025).
- **Features:** ASR (Canary, Parakeet), TTS, speaker diarization, GPU-optimized inference
- **Key Models:** Canary (multilingual ASR), Parakeet family, TitaNet (speaker embeddings)
- **License:** Apache 2.0
- **Relevance:** TitaNet speaker embeddings could be an alternative to WeSpeaker. Parakeet for transcription plugin.

#### ESPnet

- **URL:** [github.com/espnet/espnet](https://github.com/espnet/espnet)
- **Version:** 202511 (Nov 2025)
- **Description:** Most comprehensive academic speech processing toolkit.
- **Features:** ASR, TTS, speech translation, enhancement, diarization, spoken language understanding, separation, codec training, SpeechLM
- **License:** Apache 2.0
- **Relevance:** Research recipes for nearly every audio task. Good reference for model architectures.

#### Kaldi / Next-gen Kaldi (k2-fsa)

- **URL:** [github.com/kaldi-asr/kaldi](https://github.com/kaldi-asr/kaldi) / [k2-fsa.org](https://k2-fsa.org/)
- **Stars:** 15,300+
- **Description:** Classic ASR toolkit (C++) and its PyTorch successor.
- **Key Components:** Icefall (recipes), K2 (algorithms), Lhotse (data prep), Sherpa-ONNX (deployment on 12+ platforms)
- **License:** Apache 2.0
- **Relevance:** Sherpa-ONNX for lightweight inference deployment on edge devices.

#### pyannote-audio

- **URL:** [github.com/pyannote/pyannote-audio](https://github.com/pyannote/pyannote-audio)
- **Stars:** 8,000+
- **Version:** v4.0.3 (Dec 2025)
- **Description:** Neural building blocks for speaker diarization. 140k registered users, 45M monthly HuggingFace downloads.
- **Models:** community-1 (CC-BY-4.0, free), Precision-2 (commercial premium)
- **License:** MIT (library)
- **Relevance:** **Already integrated** in OpenAudio. Core diarization engine.

#### Asteroid

- **URL:** [github.com/asteroid-team/asteroid](https://github.com/asteroid-team/asteroid)
- **Description:** PyTorch audio source separation research toolkit.
- **Features:** Modular architecture (filterbanks, encoders, maskers), 6+ architectures (ConvTasNet, DualPathRNN, etc.)
- **License:** MIT
- **Relevance:** Research reference for separation architectures. OpenAudio uses SAM Audio and Demucs instead.

### 4.3 Desktop Tools

#### Audacity + OpenVINO AI Plugins (Intel)

- **URL:** [github.com/intel/openvino-plugins-ai-audacity](https://github.com/intel/openvino-plugins-ai-audacity)
- **Description:** AI effects/generators/analyzers for Audacity running locally via OpenVINO.
- **Features:** Music separation (Demucs v4), noise suppression, music generation (MusicGen), Whisper transcription, audio super-resolution
- **Strengths:** Familiar Audacity UI, runs on Intel hardware (CPU/iGPU/dGPU), no cloud needed
- **Weaknesses:** Desktop-only, single-track focus, no batch processing, no speaker tracking, no event detection
- **Relevance:** Validates the demand for local AI audio processing. OpenAudio's web-based multi-track approach is a significant differentiator.

#### Sonic Visualiser

- **URL:** [sonicvisualiser.org](https://www.sonicvisualiser.org/)
- **Version:** v5.2.1 (March 2025)
- **Description:** Desktop audio visualization, analysis, and annotation tool.
- **Strengths:** Detailed spectral analysis, annotation layers, plugin system (Vamp)
- **Weaknesses:** Desktop-only, no ML models built-in, academic-focused
- **Relevance:** Good reference for visualization approaches.

### 4.4 Commercial Competitors

#### Descript

- **URL:** [descript.com](https://www.descript.com/)
- **Type:** AI video and podcast editor
- **Key Features:** Text-based editing (edit audio by editing text), Studio Sound (noise reduction, echo removal), Overdub (voice cloning), Regenerate (fix mistakes), AI co-editor, 25+ language transcription
- **Pricing:** Free (720p watermarked), Hobbyist $12/mo, Creator $24/mo
- **Strengths:** Revolutionary text-based editing paradigm, all-in-one content creation, polished UX
- **Weaknesses:** Cloud-dependent, closed source, subscription pricing, content-creation focused (not analysis)
- **Overlap with OpenAudio:** Audio enhancement, separation, diarization — but different audience (creators vs analysts)

#### Dolby.io

- **URL:** [dolby.io](https://dolby.io/)
- **Type:** Developer API platform
- **Key Features:** Audio/video enhancement APIs, noise suppression, speech isolation, 3D audio, GDPR/HIPAA/SOC-2
- **Pricing:** Free $50 credit; pay-as-you-go from $0.0025/min; Standard $495/mo
- **Strengths:** Decades of Dolby audio engineering, enterprise-grade, compliance certifications
- **Weaknesses:** API-only (no UI), expensive at scale, cloud-only
- **Overlap with OpenAudio:** Enhancement, speech isolation — but API-only vs full platform

#### AssemblyAI

- **URL:** [assemblyai.com](https://www.assemblyai.com/)
- **Type:** Audio intelligence API
- **Key Features:** Transcription (claims 40% better accuracy), sentiment analysis, topic detection, entity detection, PII redaction, summarization, speaker ID (names from context), multichannel diarization, LLM Gateway
- **Pricing:** Pay-per-use
- **Strengths:** "Audio Intelligence" beyond transcription, LLM integration, good speaker ID
- **Weaknesses:** Cloud-only, no self-hosted option, no source separation, API-only
- **Overlap with OpenAudio:** Diarization, event detection — but OpenAudio is self-hosted with broader audio processing

#### Deepgram

- **URL:** [deepgram.com](https://deepgram.com/)
- **Type:** Voice AI API (STT, TTS, Voice Agents)
- **Key Features:** Nova-3 (90%+ accuracy, <300ms latency), Flux (conversation-native STT), Aura-2 TTS, Voice Agent API, multichannel
- **Scale:** 200,000+ developers, 50,000+ years of audio processed
- **Pricing:** ~$4.30/1000 min (Nova-3); self-hosted option available
- **Strengths:** Speed, scale, self-hosted option, voice agent platform
- **Weaknesses:** Primarily transcription-focused, no separation/enhancement/event detection
- **Overlap with OpenAudio:** Diarization — but very different scope

#### Adobe Podcast Enhance

- **URL:** [podcast.adobe.com](https://podcast.adobe.com/)
- **Type:** Browser-based AI audio platform
- **Key Features:** Enhance Speech v2 (3-step AI: voice isolation, spectral repair, dynamic balancing), Mic Check, Studio recording with per-person tracks. Named TIME Best Inventions 2025.
- **Pricing:** Free basic; Premium $9.99/mo
- **Strengths:** Adobe brand, browser-only (no install), 100M+ files enhanced
- **Weaknesses:** Enhancement-only (no analysis, separation, or diarization), cloud-only
- **Overlap with OpenAudio:** Audio enhancement — very narrow overlap

#### Sonix

- **URL:** [sonix.ai](https://sonix.ai/)
- **Type:** AI transcription and translation platform
- **Key Features:** 53+ languages, custom dictionaries (medical, legal, tech), AI analysis (summaries, themes, sentiment, entities), automated subtitles, Zapier/Zoom/Loom integrations
- **Pricing:** Standard $10/hr; Premium $22/mo + $5/hr
- **Strengths:** Professional vertical focus (legal, medical), translation
- **Weaknesses:** Transcription-centric, cloud-only, no audio processing beyond transcription
- **Overlap with OpenAudio:** Minimal — Sonix is transcription, OpenAudio is audio processing

### 4.5 Self-Hosted Transcription (Adjacent Market)

These projects handle the transcription side that OpenAudio deliberately delegates to OpenTranscribe:

| Project | URL | Description |
| --------- | ----- | ------------- |
| **OpenTranscribe** | [github.com/davidamacey/OpenTranscribe](https://github.com/davidamacey/OpenTranscribe) | Sibling project — full diarization + transcription pipeline |
| **Scriberr** | [github.com/rishikanthc/Scriberr](https://github.com/rishikanthc/Scriberr) | Self-hosted transcription with recorder, folder watcher, note-taking |
| **WhisperX** | [github.com/m-bain/whisperX](https://github.com/m-bain/whisperX) | Enhanced Whisper with word timestamps + pyannote diarization |
| **faster-whisper** | [github.com/SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Optimized Whisper on CTranslate2, INT8/FP16 |
| **whisper.cpp** | [github.com/ggml-org/whisper.cpp](https://github.com/ggml-org/whisper.cpp) | C/C++ Whisper port, WASM browser support |

---

## 5. Feature Comparison Matrix

Comparison of OpenAudio against the most relevant competitors:

| Feature | OpenAudio | ClearerVoice | audio-webui | Audacity+OV | Descript | Dolby.io | AssemblyAI |
| --------- | ----------- | ------------- | ------------- | ------------- | ---------- | ---------- | ------------ |
| **Self-hosted** | Yes | Yes | Yes | Yes (desktop) | No | No | No |
| **Web UI** | Yes | Gradio | Gradio | No (desktop) | Yes | No (API) | No (API) |
| **Multi-track editor** | Yes | No | No | No (single) | Yes | No | No |
| **Speaker diarization** | Yes | No | No | No | Yes | No | Yes |
| **Cross-file speaker tracking** | Yes | No | No | No | No | No | No |
| **Sound event detection** | Yes (521 classes) | No | No | No | No | No | Yes |
| **Source separation** | Yes (SAM+Demucs) | Yes | No | Yes (Demucs) | Yes | Yes | No |
| **Text-prompted separation** | Yes (SAM Audio) | No | No | No | No | No | No |
| **Audio enhancement** | Yes | Yes | No | Yes | Yes | Yes | No |
| **Audio embeddings search** | Yes (CLAP+OpenSearch) | No | No | No | No | No | No |
| **Feature extraction** | Yes (Essentia) | No | No | No | No | No | No |
| **Batch processing** | Yes (Collections) | No | No | No | Yes | Yes (API) | Yes (API) |
| **Export by speaker/event** | Yes | No | No | No | Partial | No | No |
| **GPU acceleration** | Yes (CUDA) | Yes | Yes | Yes (OpenVINO) | Cloud | Cloud | Cloud |
| **Temporal alignment** | Yes | No | No | No | No | No | No |
| **Database/search** | Yes (PG+OS) | No | No | No | Cloud | Cloud | Cloud |
| **Open source** | Yes | Yes | Yes | Yes | No | No | No |
| **Transcription** | Plugin* | No | Yes (TTS) | Yes (Whisper) | Yes | No | Yes |

*Via OpenTranscribe plugin integration

**Key takeaway:** OpenAudio is the only project combining multi-track web editing, diarization, event detection, text-prompted separation, and vector search in a single self-hosted platform. The cross-file speaker tracking and text-prompted separation (SAM Audio) are particularly unique.

---

## 6. Audio ML Model Catalog

### 6.1 Currently Integrated Models

| Model | Category | VRAM | License | HuggingFace / Source |
| ------- | ---------- | ------ | --------- | --------------------- |
| PyAnnote v4 (community-1) | Speaker Diarization | ~2 GB | MIT / CC-BY-4.0 | [pyannote/speaker-diarization-community-1](https://huggingface.co/pyannote/speaker-diarization-community-1) |
| SAM Audio Base | Source Separation | 5 GB (lite) / 11 GB | Research | [facebook/sam-audio-base](https://huggingface.co/facebook/sam-audio-base) |
| Demucs v4 (htdemucs) | Stem Separation | ~4 GB | MIT | [facebook/demucs](https://github.com/facebookresearch/demucs) |
| YAMNet | Event Detection | <1 GB | Apache 2.0 | [TensorFlow Hub](https://tfhub.dev/google/yamnet/1) |
| CLAP (LAION) | Audio Embeddings | ~1.5 GB | Open | [laion/clap-htsat-unfused](https://huggingface.co/laion/clap-htsat-unfused) |
| DeepFilterNet v3 | Enhancement | <1 GB (CPU) | Open | [github.com/Rikorose/DeepFilterNet](https://github.com/Rikorose/DeepFilterNet) |
| Essentia | Feature Extraction | CPU only | AGPL v3 | [github.com/MTG/essentia](https://github.com/MTG/essentia) |
| WeSpeaker | Speaker Embeddings | <1 GB | Apache 2.0 | [wespeaker](https://github.com/wenet-e2e/wespeaker) |

### 6.2 Recommended Additions — High Priority

These models would significantly improve OpenAudio's capabilities or fill critical gaps:

#### Mel-Band RoFormer — Better Music/Vocal Separation

- **What:** Frequency-band-split Transformer for music source separation
- **Why:** Dramatically outperforms Demucs on vocal separation (SDR 11.93 vs 9.20 on MUSDB18-HQ). Currently the SOTA for music stem separation.
- **VRAM:** ~4 GB
- **License:** MIT
- **Source:** [github.com/ZFTurbo/Music-Source-Separation-Training](https://github.com/ZFTurbo/Music-Source-Separation-Training)
- **HuggingFace:** [KimberleyJSN/melbandroformer](https://huggingface.co/KimberleyJSN/melbandroformer)
- **Integration:** Add as alternative to Demucs for music separation. Users can choose quality (RoFormer) vs speed (Demucs).

#### BEATs — Better Audio Event Detection

- **What:** Audio Pre-Training with Acoustic Tokenizers (Microsoft)
- **Why:** Significantly outperforms YAMNet on AudioSet (mAP 0.506 vs 0.306 — 66% improvement). Only 90M parameters — smaller than many competitors while outperforming models 3x its size. OpenBEATs extension adds multi-domain support.
- **VRAM:** <1 GB (~360 MB FP32 weights, ~180 MB FP16)
- **License:** MIT
- **Source:** [github.com/microsoft/unilm/tree/master/beats](https://github.com/microsoft/unilm/tree/master/beats)
- **HuggingFace:** [microsoft/BEATs](https://huggingface.co/microsoft/BEATs)
- **Integration:** Replace or supplement YAMNet for event detection. Keep YAMNet as lightweight fallback. BEATs is compact enough to run alongside other models.

#### Audio Spectrogram Transformer (AST) — Audio Classification

- **What:** Pure attention model for audio classification (MIT/Google)
- **Why:** Strong AudioSet performance (mAP 0.459), good general audio tagging, easy to fine-tune
- **VRAM:** ~1 GB
- **License:** BSD-3
- **Source:** [github.com/YuanGongND/ast](https://github.com/YuanGongND/ast)
- **HuggingFace:** [MIT/ast-finetuned-audioset-10-10-0.4593](https://huggingface.co/MIT/ast-finetuned-audioset-10-10-0.4593)
- **Integration:** Alternative to BEATs/YAMNet for event detection. Good balance of performance and efficiency.

#### SenseVoice (Alibaba/FunAudioLLM) — Multi-Task Audio Understanding

- **What:** Single model that does ASR + Speech Emotion Recognition + Language ID + Audio Event Detection simultaneously
- **Why:** Covers 4 tasks in 1 model. 50+ languages. Ultra-low latency (~380ms for 10s audio). Ideal for quick audio profiling.
- **VRAM:** ~2 GB
- **License:** Apache 2.0 (SenseVoice-Small), Research (SenseVoice-Large)
- **HuggingFace:** [FunAudioLLM/SenseVoiceSmall](https://huggingface.co/FunAudioLLM/SenseVoiceSmall)
- **Integration:** Use as a "quick scan" model — one pass gives emotion, language, events, and optional transcription. Excellent for initial file profiling.

#### Silero VAD v6 — Voice Activity Detection

- **What:** Production-grade voice activity detector
- **Why:** <1ms per chunk on CPU, supports 6000+ languages, MIT licensed, streaming API. Critical preprocessing step for all speech tasks.
- **VRAM:** CPU only (<100 MB RAM)
- **License:** MIT
- **Source:** [github.com/snakers4/silero-vad](https://github.com/snakers4/silero-vad)
- **Integration:** Use as preprocessing for diarization and enhancement. Detect speech vs non-speech regions before running heavier models.

#### Emotion2Vec+ — Speech Emotion Recognition

- **What:** Foundation model for speech emotion recognition
- **Why:** SOTA on multiple emotion benchmarks. Supports fine-grained emotion categories (not just positive/negative). Users analyzing interviews, calls, or podcasts want emotion metadata.
- **VRAM:** ~1 GB
- **License:** Research
- **HuggingFace:** [emotion2vec/emotion2vec_plus_large](https://huggingface.co/emotion2vec/emotion2vec_plus_large)
- **Integration:** Add emotion labels to speaker segments. Enable emotion-based querying ("find all angry segments").

#### AudioSep — "Separate Anything You Describe"

- **What:** Foundation model for open-domain audio separation using natural language queries (similar to SAM Audio but different approach)
- **Why:** Zero-shot separation of any sound described in text. Uses CLAP text encoder + separation network. Complements SAM Audio with different architecture.
- **VRAM:** ~4-8 GB
- **License:** Open source
- **Source:** [github.com/Audio-AGI/AudioSep](https://github.com/Audio-AGI/AudioSep)
- **Integration:** Alternative text-prompted separation. Compare against SAM Audio for best results per query type.
- **Key Metrics:** SDRi 7.74 dB (AudioSet), 9.14 dB (VGGSound), 10.51 dB (MUSIC)

#### EfficientAT — Lightweight Audio Tagging

- **What:** MobileNetV3-based audio tagging via Transformer-to-CNN knowledge distillation
- **Why:** Near BEATs-level accuracy (mAP 0.483) in a tiny model suitable for edge/CPU deployment. Multiple complexity levels available.
- **VRAM:** <0.5 GB (MobileNet architecture)
- **License:** Apache 2.0
- **Source:** [github.com/fschmid56/EfficientAT](https://github.com/fschmid56/EfficientAT)
- **Integration:** Use as the fast-path event detector — run on CPU while GPU handles heavier tasks. Good for real-time monitoring.

#### ATST-SED — Sound Event Detection (DCASE Champion)

- **What:** Self-supervised frame-level audio model fine-tuned for sound event detection
- **Why:** Ranked 1st in DCASE 2024 Task 4 (when combined with BEATs). Provides frame-level (temporal) event predictions, not just clip-level. ICASSP 2024.
- **VRAM:** ~1-2 GB
- **License:** Open source
- **Source:** [github.com/Audio-WestlakeU/ATST-SED](https://github.com/Audio-WestlakeU/ATST-SED)
- **Integration:** Pair with BEATs for best-in-class event detection with temporal localization (knowing *when* events occur, not just *if*).
- **Key Metrics:** PSDS1 0.587 / PSDS2 0.812 on DCASE Task 4

### 6.3 Recommended Additions — Medium Priority

#### Bandit v2 — Cinematic Audio Separation

- **What:** Music, speech, and sound effects separation model
- **Why:** Separates into dialogue/music/effects (the 3 stems used in film/TV). Useful for podcast and video audio processing.
- **VRAM:** ~3-4 GB
- **License:** Open
- **Source:** [github.com/kwatcharasupat/bandit-v2](https://github.com/kwatcharasupat/bandit-v2)
- **HuggingFace:** [kwatcharasupat/bandit-v2](https://huggingface.co/kwatcharasupat/bandit-v2)
- **Integration:** Add as separation option alongside SAM Audio and Demucs. Especially useful when users want clean dialogue tracks.

#### Basic Pitch (Spotify) — Audio-to-MIDI

- **What:** Lightweight polyphonic audio-to-MIDI converter
- **Why:** Enables music analysis workflows — detect notes, instruments, pitch. Unique capability not found in competitors.
- **VRAM:** CPU only / <1 GB GPU
- **License:** Apache 2.0
- **Source:** [github.com/spotify/basic-pitch](https://github.com/spotify/basic-pitch)
- **Integration:** Add MIDI extraction as an analysis option. Export MIDI files alongside audio.

#### Resemble Enhance — Speech Quality Enhancement

- **What:** AI speech enhancement with denoising + super-resolution
- **Why:** Goes beyond DeepFilterNet — adds super-resolution to upscale low-quality audio. Two-stage pipeline.
- **VRAM:** ~2-3 GB
- **License:** MIT
- **Source:** [github.com/resemble-ai/resemble-enhance](https://github.com/resemble-ai/resemble-enhance)
- **Integration:** Add as alternative/supplement to DeepFilterNet for cases needing super-resolution.

#### AudioSR — Audio Super-Resolution

- **What:** Versatile audio super-resolution (speech, music, environmental sounds)
- **Why:** Upscales any audio to 48kHz. Useful for restoring low-quality recordings.
- **VRAM:** ~3-4 GB
- **License:** Research
- **Source:** [github.com/haoheliu/versatile_audio_super_resolution](https://github.com/haoheliu/versatile_audio_super_resolution)
- **HuggingFace:** [haoheliu/AudioSR](https://huggingface.co/haoheliu/AudioSR)
- **Integration:** Add as post-processing option after separation or enhancement.

#### PANNs (CNN14) — Audio Tagging

- **What:** Large-scale pretrained audio neural networks for sound classification
- **Why:** Strong AudioSet performance (mAP ~0.431). Well-established, many downstream applications. Good middle ground between YAMNet and BEATs.
- **VRAM:** ~1 GB
- **License:** MIT
- **Source:** [github.com/qiuqiangkong/audioset_tagging_cnn](https://github.com/qiuqiangkong/audioset_tagging_cnn)
- **HuggingFace:** [CNN14 weights](https://huggingface.co/qiuqiangkong/panns_inference)
- **Integration:** Alternative tagging model with different accuracy/speed tradeoffs.

#### WavLM — Speech Representations

- **What:** Self-supervised speech representation model (Microsoft)
- **Why:** SOTA on SUPERB benchmark. Better than HuBERT/wav2vec2 for speaker verification, separation, and enhancement tasks. Good general-purpose audio encoder.
- **VRAM:** ~1-2 GB (Base+), ~3-4 GB (Large)
- **License:** MIT
- **HuggingFace:** [microsoft/wavlm-large](https://huggingface.co/microsoft/wavlm-large)
- **Integration:** Use as feature extractor for downstream tasks (emotion, speaker verification).

#### VoxLingua107 / SpeechBrain LID — Language Identification

- **What:** Language identification from speech audio
- **Why:** Identifies 107 languages from audio. Useful for multilingual collections and routing to appropriate models.
- **VRAM:** <1 GB
- **License:** Apache 2.0
- **HuggingFace:** [speechbrain/lang-id-voxlingua107-ecapa](https://huggingface.co/speechbrain/lang-id-voxlingua107-ecapa)
- **Integration:** Auto-detect language during file upload. Tag audio files with language metadata.

#### CAM++ — Lightweight Speaker Embeddings

- **What:** Context-Aware Masking with densely connected TDNN for speaker verification
- **Why:** Only 7M parameters (28 MB ONNX) yet outperforms ECAPA-TDNN and ResNet34. Extremely efficient for high-volume speaker clustering.
- **VRAM:** <0.5 GB
- **License:** Apache 2.0
- **Source:** [github.com/modelscope/3D-Speaker](https://github.com/modelscope/3D-Speaker)
- **HuggingFace:** [funasr/campplus](https://huggingface.co/funasr/campplus)
- **Integration:** Consider as WeSpeaker alternative — smaller, faster, competitive accuracy. INTERSPEECH 2023.

#### AEROMamba — Efficient Audio Super-Resolution

- **What:** Mamba SSM-based audio super-resolution (speech and music)
- **Why:** 14x faster than AERO with 5x less GPU memory. 15% better perceived quality. Efficient enough for batch processing.
- **VRAM:** ~1-2 GB (5x less than AERO's ~4-8 GB)
- **License:** Open source
- **Source:** [github.com/aeromamba-super-resolution/aeromamba](https://github.com/aeromamba-super-resolution/aeromamba)
- **Integration:** Lightweight super-resolution option — much more VRAM-friendly than AudioSR (16GB).

#### Look2Hear / SPMamba — Speech Separation

- **What:** Multimodal sound separation toolkit from Tsinghua (includes TDANet, SPMamba, Apollo)
- **Why:** SPMamba achieves Mamba-based SOTA for speech separation (SI-SNRi 22.5 dB on WSJ0-2Mix). S4M-tiny matches SepFormer with only 1.8M params.
- **VRAM:** ~1-4 GB depending on variant
- **License:** Open source
- **Source:** [github.com/JusperLee/Look2hear](https://github.com/JusperLee/Look2hear)
- **Integration:** Specialized speech separation when SAM Audio/Demucs are overkill (e.g., separating overlapping speakers).

### 6.4 Recommended Additions — Future / Exploratory

These models are interesting but lower priority or require significant integration work:

| Model | Category | Why Interesting | VRAM | License |
| ------- | ---------- | ---------------- | ------ | --------- |
| **Qwen2-Audio** | Audio LLM | Natural language queries about audio content ("what instruments are playing?") | ~8-16 GB | Apache 2.0 |
| **SALMONN** | Audio LLM | Dual encoder (whisper + BEATs) for audio understanding via chat | ~13 GB | Research |
| **MERT** | Music Foundation | Pre-trained for music understanding (key, tempo, genre, instrument) | ~1-2 GB | CC-BY-NC 4.0 |
| **MusicGen** | Music Generation | Text-to-music generation (if generation features are ever added) | ~4-8 GB | CC-BY-NC 4.0 |
| **AudioLDM 2** | Audio Generation | Text-to-audio generation with latent diffusion | ~4-8 GB | Research |
| **Bark** | TTS | High-quality text-to-speech with emotion/style control | ~4-6 GB | MIT |
| **ECAPA-TDNN** | Speaker Embeddings | Alternative to WeSpeaker for speaker verification | <1 GB | Apache 2.0 |
| **TitaNet-Large** | Speaker Embeddings | NVIDIA's 23M-param speaker model, 0.66% EER on VoxCeleb1, CC-BY-4.0 | <1 GB | CC-BY-4.0 |
| **VoiceFixer** | Speech Restoration | General speech restoration (noise, reverb, clipping, low-res in one model), 99M params | ~1-2 GB | MIT |
| **NVSR** | Super-Resolution | Neural vocoder-based speech SR (2kHz→44.1kHz), 99M params, outperforms WSRGlow/Nu-wave | ~1-2 GB | Open |
| **Neural Audio Fingerprint** | Fingerprinting | Detect duplicate/similar audio across collections | ~1 GB | Research |
| **Chromaprint/AcoustID** | Fingerprinting | Music identification (like Shazam) | CPU only | LGPL |
| **Madmom** | Music Analysis | Beat tracking, tempo estimation, chord detection | CPU only | BSD |
| **HuBERT** | Representations | Self-supervised speech representations, good for many downstream tasks | ~1-2 GB | MIT |

### 6.5 Model Comparison by Task

#### Source Separation Models (Best → Good)

| Model | Quality (SDR) | VRAM | Speed | Best For |
| ------- | -------------- | ------ | ------- | ---------- |
| **Mel-Band RoFormer** | 11.93 (vocals) | ~4-8 GB | Medium | Music stem separation (SOTA quality) |
| **SAM Audio Base** | N/A (text-prompted) | 5 GB (lite) | Slow | Extracting specific sounds by text query |
| **AudioSep** | SDRi 7.74 (text-prompted) | ~4-8 GB | Medium | Zero-shot separation via text description |
| **Demucs v4 (htdemucs_ft)** | 9.20 | ~3-7 GB | Fast | Music stems when speed matters |
| **SPMamba** | SI-SNRi 22.5 | ~1-4 GB | Fast | Speech-only separation (overlapping speakers) |
| **Bandit v2** | N/A (dialogue/music/fx) | ~4-6 GB | Medium | Film/podcast dialogue isolation |
| **Spleeter** | ~5.9 | ~2 GB | Very Fast | Quick-and-dirty separation |

#### Audio Event Detection Models (Best → Good)

| Model | AudioSet mAP | VRAM | Speed | Best For |
| ------- | ------------- | ------ | ------- | ---------- |
| **BEATs (iter3+)** | 0.506 | <1 GB | Medium | Highest accuracy event detection (90M params) |
| **ATST-SED + BEATs** | PSDS1 0.587 | ~2-3 GB | Medium | Temporal event localization (1st DCASE 2024) |
| **EfficientAT** | 0.483 | <0.5 GB | Very Fast | Edge/CPU deployment, real-time monitoring |
| **AST** | 0.459 | ~1 GB | Fast | Good balance of accuracy and speed |
| **HTS-AT** | ~0.47 | ~1 GB | Fast | Event localization, 35% fewer params than AST |
| **PANNs CNN14** | 0.431 | ~1 GB | Fast | Well-established, many derivatives |
| **YAMNet** | 0.306 | <1 GB | Very Fast | Lightweight, TFLite compatible |

#### Speaker Embedding Models

| Model | Verification EER | Dims | VRAM | Source |
| ------- | ----------------- | ------ | ------ | -------- |
| **WeSpeaker (ResNet)** | ~1.0% | 256 | <1 GB | Already integrated |
| **ECAPA-TDNN** | ~0.87% | 192 | <1 GB | SpeechBrain |
| **TitaNet-Large** | 0.66% | 192 | <1 GB (23M params, 102MB checkpoint) | [NeMo](https://huggingface.co/nvidia/speakerverification_en_titanet_large) |
| **CAM++** | ~0.72% | 512 | <0.5 GB (7M params, 28MB ONNX) | [3D-Speaker](https://huggingface.co/funasr/campplus) |

---

## 7. Gap Analysis

### 7.1 What OpenAudio is Missing vs the Market

| Gap | Priority | Competitor Has It | Recommendation |
| ----- | ---------- | ------------------ | ---------------- |
| **Better separation models** | High | Mel-Band RoFormer dominates leaderboards | Add RoFormer as primary, keep Demucs as fast fallback |
| **Better event detection** | High | BEATs is 66% more accurate than YAMNet | Add BEATs/AST, keep YAMNet as lightweight option |
| **Speech emotion detection** | High | AssemblyAI, Descript | Add Emotion2Vec+ for emotion labels on segments |
| **Language identification** | Medium | AssemblyAI, Sonix | Add VoxLingua107 for auto language detection |
| **Voice activity detection** | Medium | pyannote has it, but standalone is useful | Add Silero VAD as preprocessing step |
| **Audio super-resolution** | Medium | Adobe Enhance, Resemble | Add AudioSR or Resemble Enhance |
| **Multi-task quick scan** | Medium | No competitor has this | Add SenseVoice for instant audio profiling |
| **Music-specific analysis** | Medium | Sonic Visualiser | Add Basic Pitch (MIDI), MERT (music features) |
| **Audio LLM queries** | Low | No self-hosted competitor | Future: Qwen2-Audio for natural language audio queries |
| **Audio generation** | Low | Audiocraft, Bark | Not a priority (analysis-focused) |
| **Audio fingerprinting** | Low | Commercial services | Future: duplicate detection across collections |
| **Transcription** | By design | Descript, AssemblyAI, etc. | OpenTranscribe plugin (see Section 8) |
| **Real-time streaming** | Low | Dolby.io, Deepgram | Not a priority for batch analysis platform |

### 7.2 Technical Gaps

| Gap | Impact | Recommendation |
| ----- | -------- | ---------------- |
| **Model hot-swapping** | Users can't easily switch between models for same task | Enhance registry to allow per-task model selection in UI |
| **ONNX Runtime support** | Some models only available in ONNX | Add ONNX Runtime alongside PyTorch/TF for broader model support |
| **CPU-only mode** | Not all users have GPUs | Ensure all critical features work on CPU (slower but functional) |
| **Batch queue management** | Users processing many files need visibility | Add queue depth, ETA, and priority controls in UI |
| **Result comparison** | Users can't compare results from different models | Add A/B comparison view for separation/enhancement results |
| **Plugin/extension API** | Can't add custom models without code changes | Design plugin API for user-contributed model wrappers |
| **API documentation** | No OpenAPI/Swagger docs for external integrations | Auto-generate from FastAPI (already built-in, just expose) |

### 7.3 Unique Strengths to Emphasize

These features give OpenAudio a defensible position that no competitor matches:

1. **Cross-file speaker tracking** — No open-source competitor does this. Commercial tools barely do it.
2. **Text-prompted separation (SAM Audio)** — Unique capability. "Extract the dog barking" from a recording.
3. **SAM Audio Lite Mode** — Enables SAM Audio on consumer GPUs (6GB). Novel optimization.
4. **Multi-track alignment** — Upload multiple recordings of the same event, auto-align them temporally.
5. **Vector search over audio** — Query audio by semantic similarity using CLAP embeddings + OpenSearch.
6. **Self-hosted with full ML pipeline** — No cloud dependency, full data ownership.

---

## 8. OpenTranscribe Plugin Architecture

### 8.1 Design Philosophy

OpenAudio focuses on **sound processing** (separation, detection, enhancement, analysis). OpenTranscribe focuses on **speech-to-text** (transcription, diarization, translation). Together they cover the full audio intelligence spectrum.

### 8.2 Integration Concept

```text
┌─────────────────────────────────────────────────────────────────┐
│                     OpenTranscribe (Primary UI)                  │
│  ┌─────────────┐  ┌──────────────┐  ┌────────────────────────┐ │
│  │ Transcription│  │ Speaker View │  │ Audio Processing Tab   │ │
│  │ Editor       │  │ (diarization)│  │ (OpenAudio Plugin)     │ │
│  └─────────────┘  └──────────────┘  └────────────────────────┘ │
│         │                │                      │               │
│         v                v                      v               │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │              OpenTranscribe Backend API                      ││
│  └──────────────────────────┬──────────────────────────────────┘│
└─────────────────────────────┼───────────────────────────────────┘
                              │ Plugin API calls
                              v
┌─────────────────────────────────────────────────────────────────┐
│                     OpenAudio (Processing Backend)               │
│  ┌──────────┐  ┌───────────┐  ┌────────────┐  ┌─────────────┐ │
│  │ SAM Audio│  │ Demucs    │  │ YAMNet     │  │ DeepFilter  │ │
│  │ RoFormer │  │ Bandit v2 │  │ BEATs      │  │ AudioSR     │ │
│  └──────────┘  └───────────┘  └────────────┘  └─────────────┘ │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │ Celery Workers (GPU/CPU queues) + Model Registry          │  │
│  └──────────────────────────────────────────────────────────┘  │
│  ┌──────────────┐  ┌───────────┐  ┌──────────────────────┐    │
│  │ PostgreSQL   │  │ Redis     │  │ MinIO (shared)       │    │
│  └──────────────┘  └───────────┘  └──────────────────────┘    │
└─────────────────────────────────────────────────────────────────┘
```

### 8.3 Plugin API Design

```text
# OpenAudio exposes these endpoints for OpenTranscribe:

POST /api/v1/plugin/process
  body: { file_id, task: "separate|detect|enhance|analyze", options: {} }
  → Returns: task_id for polling

GET  /api/v1/plugin/status/{task_id}
  → Returns: { status, progress, result_url }

GET  /api/v1/plugin/results/{task_id}
  → Returns: { segments, events, separated_tracks, features }

GET  /api/v1/plugin/models
  → Returns: available models, VRAM status, capabilities

POST /api/v1/plugin/health
  → Returns: worker status, GPU availability, queue depth
```

### 8.4 Shared Infrastructure

When deployed together, OpenAudio and OpenTranscribe can share:

- **MinIO** — Single object store for audio files
- **Redis** — Shared broker (separate queues)
- **PostgreSQL** — Separate databases, same server
- **CUDA** — Time-share GPU between transcription and processing workers

### 8.5 Installation Modes

| Mode | Description | Containers |
| ------ | ------------- | ------------ |
| **OpenAudio Standalone** | Full platform with its own UI | Frontend + Backend + Workers + DB |
| **OpenTranscribe Standalone** | Full transcription platform | Frontend + Backend + Workers + DB |
| **Combined (Plugin Mode)** | OpenTranscribe UI + OpenAudio processing | OT Frontend + OT Backend + OA Backend + Shared Workers + Shared DB |

```bash
# Standalone
./openaudio.sh start

# Plugin mode (alongside OpenTranscribe)
./openaudio.sh start --plugin-mode
# This starts only: OA backend, OA workers, shared Redis/MinIO
# OpenTranscribe's UI adds an "Audio Processing" tab that talks to OA backend
```

---

## 9. Recommendations & Roadmap

### 9.1 Immediate Improvements (High Impact, Reasonable Effort)

1. **Add Mel-Band RoFormer for separation**
   - *Rationale:* 2x better vocal separation than Demucs. Drop-in replacement.
   - *Effort:* New model wrapper + registry entry + UI model selector

2. **Add BEATs for event detection**
   - *Rationale:* 66% better accuracy than YAMNet. Keep YAMNet as lightweight fallback.
   - *Effort:* New model wrapper + registry entry + option to choose model

3. **Add Silero VAD preprocessing**
   - *Rationale:* Quick speech/non-speech detection enables smarter pipeline routing.
   - *Effort:* Small wrapper, runs on CPU, add as preprocessing step

4. **Add SenseVoice quick-scan**
   - *Rationale:* One model pass gives emotion + language + events + optional transcription. Ideal for file upload profiling.
   - *Effort:* New model wrapper + "Quick Scan" button in UI

5. **Add Emotion2Vec+ for speech emotion**
   - *Rationale:* Users analyzing interviews/calls/podcasts want emotion metadata on segments.
   - *Effort:* Model wrapper + add emotion labels to speaker_segments table + UI display

### 9.2 Medium-Term Enhancements

1. **Language auto-detection** (VoxLingua107)
   - Auto-tag files with language on upload

2. **Audio super-resolution** (AudioSR or Resemble Enhance)
   - Restore low-quality recordings before analysis

3. **Model selection UI**
   - Let users choose which model to use per task (e.g., RoFormer vs Demucs for separation)
   - Show VRAM usage and quality tradeoffs

4. **Bandit v2 for dialogue/music/effects separation**
   - Complement SAM Audio for cinematic audio workflows

5. **Basic Pitch integration**
    - Audio-to-MIDI extraction for music analysis workflows

6. **OpenTranscribe plugin API**
    - Define and implement the plugin endpoints described in Section 8.3
    - Shared MinIO and Redis configuration

### 9.3 Longer-Term Vision

1. **Audio LLM integration** (Qwen2-Audio)
    - Natural language queries over audio ("what instruments are playing in this segment?")

2. **Plugin/extension API**
    - Allow users to add custom model wrappers without modifying core code

3. **Audio fingerprinting**
    - Detect duplicates and similar audio across collections

4. **Result comparison view**
    - A/B compare outputs from different models (e.g., Demucs vs RoFormer separation)

5. **CPU-only mode**
    - Ensure all core features work without GPU (slower but functional)
    - ONNX Runtime for efficient CPU inference

6. **Music-specific analysis suite**
    - MERT for music understanding, Madmom for beat tracking, chord detection

### 9.4 Name Decision

Given the conflicts documented in Section 2, consider:

- **Short-term:** Keep "OpenAudio" — the GitHub repo `davidamacey/OpenAudio` is distinct enough, and the project is self-hosted (not competing for domain/brand).
- **Long-term:** If the project gains significant traction, evaluate renaming to avoid confusion with Hanabi AI's "OpenAudio S1" (which owns openaudio.com and is growing in the AI audio space).
- **Recommended alternatives** if renaming: AudioBench, AudioLens, SoundScope, AudioPlex (see Section 2.4 for full analysis).

---

## Appendix A: Source Links

### Open-Source Projects

- [ClearerVoice-Studio](https://github.com/modelscope/ClearerVoice-Studio) — Speech enhancement/separation toolkit (Alibaba)
- [audio-webui](https://github.com/gitmylo/audio-webui) — Web UI for audio neural networks
- [AudioSep](https://github.com/Audio-AGI/AudioSep) — "Separate Anything You Describe"
- [Look2Hear](https://github.com/JusperLee/Look2hear) — Multimodal sound separation toolkit (Tsinghua)
- [Moseca](https://github.com/fabiogra/moseca) — Streamlit source separation
- [Waveform Playlist](https://github.com/naomiaro/waveform-playlist) — Multi-track web audio editor
- [SpeechBrain](https://github.com/speechbrain/speechbrain) — General speech toolkit
- [NVIDIA NeMo](https://github.com/NVIDIA-NeMo/NeMo) — Scalable speech AI
- [ESPnet](https://github.com/espnet/espnet) — End-to-end speech processing
- [Kaldi / k2-fsa](https://k2-fsa.org/) — Classic + next-gen ASR toolkit
- [pyannote-audio](https://github.com/pyannote/pyannote-audio) — Speaker diarization
- [Asteroid](https://github.com/asteroid-team/asteroid) — Source separation research
- [Audiocraft](https://github.com/facebookresearch/audiocraft) — Audio generation (Meta)
- [SAM Audio](https://github.com/facebookresearch/sam-audio) — Segment Anything in Audio (Meta)
- [Demucs](https://github.com/facebookresearch/demucs) — Music source separation (Meta, archived)
- [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet) — Speech enhancement
- [Silero VAD](https://github.com/snakers4/silero-vad) — Voice activity detection
- [Basic Pitch](https://github.com/spotify/basic-pitch) — Audio to MIDI (Spotify)
- [Resemble Enhance](https://github.com/resemble-ai/resemble-enhance) — Speech enhancement
- [EfficientAT](https://github.com/fschmid56/EfficientAT) — Lightweight audio tagging
- [ATST-SED](https://github.com/Audio-WestlakeU/ATST-SED) — Sound event detection (DCASE 2024 winner)
- [3D-Speaker](https://github.com/modelscope/3D-Speaker) — Speaker verification toolkit (CAM++)
- [AEROMamba](https://github.com/aeromamba-super-resolution/aeromamba) — Efficient audio super-resolution
- [VoiceFixer](https://github.com/haoheliu/voicefixer) — General speech restoration
- [OpenVINO Audacity Plugins](https://github.com/intel/openvino-plugins-ai-audacity) — AI for Audacity (Intel)
- [Sonic Visualiser](https://www.sonicvisualiser.org/) — Desktop audio analysis
- [Chromaprint](https://github.com/acoustid/chromaprint) — Audio fingerprinting
- [Dejavu](https://github.com/worldveil/dejavu) — Audio fingerprint recognition
- [Neural Audio Fingerprint](https://github.com/mimbres/neural-audio-fp) — Learned audio fingerprinting
- [Madmom](https://github.com/CPJKU/madmom) — Music analysis (beat, tempo, chord)
- [WhisperX](https://github.com/m-bain/whisperX) — Enhanced Whisper
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) — Optimized Whisper
- [whisper.cpp](https://github.com/ggml-org/whisper.cpp) — C/C++ Whisper port

### HuggingFace Models

- [pyannote/speaker-diarization-community-1](https://huggingface.co/pyannote/speaker-diarization-community-1)
- [facebook/sam-audio-base](https://huggingface.co/facebook/sam-audio-base)
- [laion/clap-htsat-unfused](https://huggingface.co/laion/clap-htsat-unfused)
- [microsoft/BEATs](https://huggingface.co/microsoft/BEATs)
- [MIT/ast-finetuned-audioset-10-10-0.4593](https://huggingface.co/MIT/ast-finetuned-audioset-10-10-0.4593)
- [FunAudioLLM/SenseVoiceSmall](https://huggingface.co/FunAudioLLM/SenseVoiceSmall)
- [emotion2vec/emotion2vec_plus_large](https://huggingface.co/emotion2vec/emotion2vec_plus_large)
- [microsoft/wavlm-large](https://huggingface.co/microsoft/wavlm-large)
- [nvidia/speakerverification_en_titanet_large](https://huggingface.co/nvidia/speakerverification_en_titanet_large)
- [funasr/campplus](https://huggingface.co/funasr/campplus)
- [m-a-p/MERT-v1-330M](https://huggingface.co/m-a-p/MERT-v1-330M)
- [ResembleAI/resemble-enhance](https://huggingface.co/ResembleAI/resemble-enhance)
- [haoheliu/AudioSR](https://huggingface.co/haoheliu/AudioSR)
- [Qwen/Qwen2-Audio-7B-Instruct](https://huggingface.co/Qwen/Qwen2-Audio-7B-Instruct)
- [speechbrain/lang-id-voxlingua107-ecapa](https://huggingface.co/speechbrain/lang-id-voxlingua107-ecapa)
- [speechbrain/spkrec-ecapa-voxceleb](https://huggingface.co/speechbrain/spkrec-ecapa-voxceleb)
- [speechbrain/lang-id-voxlingua107-ecapa](https://huggingface.co/speechbrain/lang-id-voxlingua107-ecapa)
- [KimberleyJSN/melbandroformer](https://huggingface.co/KimberleyJSN/melbandroformer)
- [kwatcharasupat/bandit-v2](https://huggingface.co/kwatcharasupat/bandit-v2)
- [haoheliu/AudioSR](https://huggingface.co/haoheliu/AudioSR)

### Commercial Platforms

- [Descript](https://www.descript.com/)
- [Dolby.io](https://dolby.io/)
- [AssemblyAI](https://www.assemblyai.com/)
- [Deepgram](https://deepgram.com/)
- [Adobe Podcast](https://podcast.adobe.com/)
- [Sonix](https://sonix.ai/)

### Name Conflicts

- [openaudio.com](https://openaudio.com/) — Hanabi AI / Fish Audio
- [github.com/openaudio](https://github.com/openaudio) — Audius Protocol
- [github.com/webprofusion/OpenAudio](https://github.com/webprofusion/OpenAudio) — Curated list
- [openaudiohome.com](https://www.openaudiohome.com/) — Hardware company
- [Bose OpenAudio](https://www.bose.com/stories/what-are-open-ear-headphones) — Earbuds technology
- [OpenAudio Siren](https://www.linsoul.com/products/openaudio-siren) — IEM brand
