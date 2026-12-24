---
sidebar_position: 4
---

# Uninstall

This removes the containers and **all recordings and labels**. It asks first.

```bash
./openaudio.sh purge
docker image rm davidamacey/openaudio-backend davidamacey/openaudio-gpu davidamacey/openaudio-frontend davidamacey/openaudio-postgres
```

Remove the image `ENGINE_IMAGE` names too. Then delete the installation folder, and the model stores if
`MODEL_STORE_DIR` or `ENGINE_MODELS_DIR` points elsewhere.

`purge` removes the data volumes of this instance only. It never removes a model store.
