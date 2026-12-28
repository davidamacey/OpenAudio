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

With [the engine of OpenTranscribe](../installation/gpu-cards.md#the-engine-of-opentranscribe), first start OpenTranscribe
without `openaudio` in `--with-engine-share`. Its engine has the recordings mounted, and `purge` stops while it does.

`purge` removes the data volumes of this instance only. It never removes a model store.
