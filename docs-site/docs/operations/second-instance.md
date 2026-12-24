---
sidebar_position: 5
---

# A second instance

Give it another name (`COMPOSE_PROJECT_NAME`, which names its containers, volumes and data), its own folder and
its own ports. It can share the model stores of the first.

```bash
curl -fsSL https://raw.githubusercontent.com/davidamacey/OpenAudio/v0.2.0/setup-openaudio.sh |
    COMPOSE_PROJECT_NAME=openaudio2 OPENAUDIO_DIR="$HOME/openaudio2" MODEL_STORE_DIR="$HOME/openaudio/model_store" \
        ENGINE_MODELS_DIR="$HOME/openaudio/engine_models" GPU_DEVICE_ID=1 \
        FRONTEND_PORT=6473 BACKEND_PORT=6474 FLOWER_PORT=6475 POSTGRES_PORT=6476 REDIS_PORT=6477 \
        PUBLIC_BASE_URL=http://localhost:6473 bash -s -- --no-models
cd ~/openaudio2
./openaudio.sh start
```

Both instances use the same published images. Images built from a checkout (`--dev`, `--build`) carry the
instance's name, so a build of one never replaces those of the other. Each has its own audio engine; on one card
(`GPU_DEVICE_ID`) they share its memory with both GPU workers, and the second one needs `GPU_SHARE_CARD=true`. On an Open WebUI network the
second API is named `openaudio2-api`.
