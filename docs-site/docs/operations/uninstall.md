---
sidebar_position: 4
---

# Uninstall

This removes the containers and **all recordings and labels**. It asks first.

```bash
./openaudio.sh purge
docker image rm davidamacey/openaudio-backend davidamacey/openaudio-gpu davidamacey/openaudio-frontend davidamacey/openaudio-postgres
```

Then delete the installation folder, and the model store if `MODEL_STORE_DIR` points elsewhere.

`purge` removes the data volumes of this instance only. It never removes the model store.
