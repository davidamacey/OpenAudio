---
sidebar_label: FAQ
sidebar_position: 1
---

# Frequently asked questions

## Does my audio leave my machine?

Not unless you configure it. See [Security](./installation/security.md#privacy).

## Do I need a GPU?

No, to start. Most analysis needs one. See [Without a GPU](./installation/without-a-gpu.md).

## Are my original files changed?

No. Cleaned, extracted, trimmed, split and redacted audio are new recordings linked to the original.

## Are there user accounts?

No. Everyone who can reach the app sees everything.

## Can I use the results commercially?

It depends on the model that made them. Some licences are non-commercial. See [Models](./models/overview.md).

## Can I use my own transcription server?

No. The audio engine [transcribes](./user-guide/transcription.md), in the same job as the rest of the analysis.

## Can I run two copies?

Yes. See [A second instance](./operations/second-instance.md).

## Where are the API docs?

At `http://localhost:5474/docs` on a running server, and in the [API reference](./api-reference/overview.md).

## Why does a job stay queued?

The GPU worker does one job at a time, or there is no GPU worker. See
[Troubleshooting](./operations/troubleshooting.md#jobs-stay-queued).
