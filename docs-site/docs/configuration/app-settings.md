---
sidebar_position: 2
---

# App settings

The **Settings** page holds the analysis defaults. They are stored in the database and apply to everyone.

| Setting | Meaning |
| --- | --- |
| Analyze every upload | Run the chosen steps after each upload or import. On by default. |
| Steps | Which [analysis steps](../user-guide/analysis.md) run. The default is speech detection, speakers, measurements, speech quality and search by description. **Sound quality** is off until you tick it, and needs its model on the audio engine. |
| Spoken language | Fix the language, or leave it to detection. |
| Number of speakers | A fixed number or a range. |
| Sound event threshold | **Measured for each sound** (the default) leaves it to the audio engine, which has one for every sound it reports. **One for all sounds** uses your number instead. |
| Speech detection threshold | How sure the speech model must be. |

An analysis you start later, of one recording or of many, uses the language, the number of speakers and the thresholds
saved here too. A request to the API that has `options` of its own uses those alone. Jobs from a chat tool have their own
parameters and do not read these.

`engine_steps_off` in `PUT /api/v1/settings` switches off steps of the audio engine (`events`, `emotion`,
`language`, `voice`, `noise`, `sound_quality`). With an engine they then run nowhere, and a request for one says that it is switched off. It
has no control on the page. Jobs from a chat tool follow it too.

The duplicate check runs on every upload.

The page also shows which model engines are ready, and has copy boxes for connecting a chat tool.

> Screenshot pending: the Settings page.

Without a GPU, untick the steps that need one.
