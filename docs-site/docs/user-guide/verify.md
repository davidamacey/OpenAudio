---
sidebar_position: 17
---

# Verify the original

OpenAudio stores the SHA-256 of each file as it arrives. You can check that the stored original still matches.

1. Open the **Jobs** tab of a recording.
2. Under **File integrity**, press **Check the original**.

The check reads the whole file in a worker, then shows the result and the stored SHA-256. The result is kept for
five minutes.

> Screenshot pending: the File integrity result in the Jobs tab.

Through the API, `POST /api/v1/recordings/{recording_id}/verify` answers `202` with a check id. Poll
`GET /api/v1/recordings/{recording_id}/verify/{check_id}`.
