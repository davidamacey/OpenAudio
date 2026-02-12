<script lang="ts">
  import Modal from "./Modal.svelte";
  import {
    AudioLines,
    Users,
    Search,
    Scissors,
    Sparkles,
    Shield,
    Upload,
    Cpu,
    BarChart3,
    Download,
    Mic,
    Activity,
    Heart,
  } from "lucide-svelte";

  interface Props {
    open: boolean;
  }

  let { open = $bindable(false) }: Props = $props();

  const features = [
    {
      icon: Users,
      title: "Speaker Diarization",
      description:
        "Identify and track speakers across multiple recordings with PyAnnote v4 and WeSpeaker embeddings",
    },
    {
      icon: Search,
      title: "Sound Event Detection",
      description:
        "Detect and classify audio events with YAMNet (521 classes), BEATs (527 classes), or AST models",
    },
    {
      icon: Scissors,
      title: "Audio Separation",
      description:
        "Isolate individual sound sources using SAM Audio and Demucs models",
    },
    {
      icon: Sparkles,
      title: "Audio Enhancement",
      description:
        "Remove noise and improve audio quality with DeepFilterNet",
    },
    {
      icon: Heart,
      title: "Emotion Detection",
      description:
        "Detect speech emotions using Emotion2Vec+ Large with per-speaker segment analysis",
    },
    {
      icon: Activity,
      title: "Voice Activity Detection",
      description:
        "Detect speech vs silence with Silero VAD v6 - lightweight, CPU-only",
    },
    {
      icon: Mic,
      title: "Zero-Shot Classification",
      description:
        "Classify audio with custom text queries using CLAP - no retraining needed",
    },
    {
      icon: BarChart3,
      title: "Cross-File Analysis",
      description:
        "Cluster speakers and analyze patterns across entire collections",
    },
    {
      icon: Shield,
      title: "Self-Hosted & Private",
      description:
        "All processing happens locally - your audio never leaves your infrastructure",
    },
  ];

  const steps = [
    {
      title: "Upload Audio",
      description:
        "Upload audio or video files to your library",
    },
    {
      title: "Analyze",
      description:
        "Run diarization, event detection, or separation on individual files",
    },
    {
      title: "Organize",
      description:
        "Group related files into collections for cross-file analysis",
    },
    {
      title: "Explore & Export",
      description:
        "Browse results and export selected regions or speakers",
    },
  ];

  const credits = [
    {
      category: "AI / Machine Learning",
      links: [
        {
          name: "PyAnnote Audio",
          desc: "Speaker diarization toolkit",
          url: "https://github.com/pyannote/pyannote-audio",
        },
        {
          name: "WeSpeaker",
          desc: "Speaker embeddings (256-dim)",
          url: "https://github.com/wenet-e2e/wespeaker",
        },
        {
          name: "SAM Audio",
          desc: "Segment Anything Model for audio",
          url: "https://github.com/facebookresearch/sam-audio",
        },
        {
          name: "Demucs",
          desc: "Music source separation",
          url: "https://github.com/facebookresearch/demucs",
        },
        {
          name: "YAMNet",
          desc: "Audio event classification (TF)",
          url: "https://github.com/tensorflow/models/tree/master/research/audioset/yamnet",
        },
        {
          name: "BEATs",
          desc: "Audio event classification (Microsoft)",
          url: "https://github.com/microsoft/unilm/tree/master/beats",
        },
        {
          name: "AST",
          desc: "Audio Spectrogram Transformer (MIT)",
          url: "https://github.com/YuanGongND/ast",
        },
        {
          name: "CLAP",
          desc: "Zero-shot audio classification",
          url: "https://github.com/LAION-AI/CLAP",
        },
        {
          name: "Emotion2Vec+",
          desc: "Speech emotion recognition",
          url: "https://github.com/ddlBoJack/emotion2vec",
        },
        {
          name: "Silero VAD",
          desc: "Voice activity detection",
          url: "https://github.com/snakers4/silero-vad",
        },
        {
          name: "DeepFilterNet",
          desc: "Real-time speech enhancement",
          url: "https://github.com/Rikorose/DeepFilterNet",
        },
        {
          name: "Essentia",
          desc: "Audio analysis (BPM, key, loudness)",
          url: "https://github.com/MTG/essentia",
        },
      ],
    },
    {
      category: "Backend & Infrastructure",
      links: [
        {
          name: "FastAPI",
          desc: "Modern Python web framework",
          url: "https://github.com/fastapi/fastapi",
        },
        {
          name: "Celery",
          desc: "Distributed task queue",
          url: "https://github.com/celery/celery",
        },
        {
          name: "PostgreSQL",
          desc: "Relational database",
          url: "https://github.com/postgres/postgres",
        },
        {
          name: "OpenSearch",
          desc: "Vector search engine",
          url: "https://github.com/opensearch-project/OpenSearch",
        },
      ],
    },
    {
      category: "Frontend",
      links: [
        {
          name: "SvelteKit",
          desc: "Full-stack web framework",
          url: "https://github.com/sveltejs/kit",
        },
        {
          name: "TypeScript",
          desc: "Typed JavaScript",
          url: "https://github.com/microsoft/TypeScript",
        },
        {
          name: "Tailwind CSS",
          desc: "Utility-first CSS framework",
          url: "https://github.com/tailwindlabs/tailwindcss",
        },
      ],
    },
  ];
</script>

<Modal bind:open title="About OpenAudio" size="full">
  <div class="space-y-8">
    <!-- Intro -->
    <div>
      <div class="flex items-center gap-3 mb-3">
        <AudioLines class="w-8 h-8 text-primary-500" />
        <span class="text-xl font-bold text-white">OpenAudio</span>
      </div>
      <p class="text-primary-400 font-medium mb-2">
        AI-Powered Audio Processing Platform
      </p>
      <p class="text-gray-400 text-sm leading-relaxed">
        Multi-file audio analysis, cross-recording speaker tracking, and
        intelligent audio extraction. Transform audio files into structured,
        searchable content using state-of-the-art ML models.
      </p>
      <div class="mt-4 p-3 bg-blue-500/10 border border-blue-500/30 rounded-lg">
        <p class="text-sm text-blue-300">
          <span class="font-medium">Audio Processing Focus:</span> This platform is designed for audio analysis.
          Video files are supported for convenience — audio will be automatically extracted and processed,
          but video content is not analyzed or stored.
        </p>
      </div>
    </div>

    <!-- Features -->
    <div>
      <h3 class="text-white font-semibold mb-4">Key Features</h3>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {#each features as feature}
          {@const Icon = feature.icon}
          <div class="flex gap-3 p-3 rounded-lg bg-gray-700/30">
            <div class="flex-shrink-0 p-1.5 bg-primary-500/10 rounded-lg">
              <Icon class="w-4 h-4 text-primary-400" />
            </div>
            <div>
              <h4 class="text-sm font-medium text-white">{feature.title}</h4>
              <p class="text-xs text-gray-400 mt-0.5">
                {feature.description}
              </p>
            </div>
          </div>
        {/each}
      </div>
    </div>

    <!-- How it Works -->
    <div>
      <h3 class="text-white font-semibold mb-4">How It Works</h3>
      <div class="space-y-3">
        {#each steps as step, i}
          <div class="flex items-start gap-3">
            <div
              class="flex-shrink-0 w-7 h-7 bg-primary-500 text-white rounded-full flex items-center justify-center text-xs font-bold"
            >
              {i + 1}
            </div>
            <div>
              <h4 class="text-sm font-medium text-white">{step.title}</h4>
              <p class="text-xs text-gray-400 mt-0.5">{step.description}</p>
            </div>
          </div>
        {/each}
      </div>
    </div>

    <!-- Credits -->
    <div>
      <h3 class="text-white font-semibold mb-4">Built With</h3>
      <p class="text-gray-400 text-sm mb-4">
        OpenAudio is built on these open-source projects:
      </p>
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {#each credits as group}
          <div>
            <h4 class="text-xs font-semibold text-gray-300 uppercase tracking-wider mb-2">
              {group.category}
            </h4>
            <div class="space-y-1">
              {#each group.links as link}
                <a
                  href={link.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  class="block px-2 py-1.5 rounded text-sm text-gray-400 hover:text-primary-400 hover:bg-gray-700/50 transition-colors"
                >
                  <span class="font-medium">{link.name}</span>
                  <span class="text-xs text-gray-500"> - {link.desc}</span>
                </a>
              {/each}
            </div>
          </div>
        {/each}
      </div>
    </div>

    <!-- Version -->
    <div class="text-center pt-4 border-t border-gray-700">
      <p class="text-xs text-gray-500 italic">
        OpenAudio v1.0.0
      </p>
    </div>
  </div>
</Modal>
