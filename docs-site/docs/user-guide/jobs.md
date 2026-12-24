---
sidebar_position: 16
---

# Jobs and batches

Long work runs as jobs. The **Jobs** page lists them, with filters for status and kind. A job started by a chat
tool is marked.

> Screenshot pending: the Jobs page.

## Status

Queued, running, cancelling, succeeded, failed, cancelled or skipped.

The GPU worker runs one job at a time, so other GPU jobs wait in the queue.

## Jobs with steps

An analysis is one parent job with one child per step. The steps run one after another. When one fails, the rest
are skipped and the parent fails.

## Batches

**Clean** and **Analyze** on several recordings make one batch job, as do extract, trim and split through the API.
A batch takes up to 500 recordings. At most `BATCH_WAVE_SIZE` of them (8 by default) are queued or running at
once.

## Cancel and retry

- **Cancel** stops a job and everything under it. A running step stops at its next checkpoint.
- **Retry** starts a failed, cancelled or skipped job again with the same settings. A pipeline job cannot be
  retried.

## When a job is failed for you

| Case | Result |
| --- | --- |
| Queued and not picked up for 12 hours | Failed, for example when there is no GPU worker |
| Its worker was killed, for a job of the audio engine | Sent again within minutes; an analysis finds the engine's work, cleaning and extraction start over |
| Running for more than about 6 hours | Failed; a job of the audio engine is tried again |
| Delivered `JOB_MAX_DELIVERIES` times without finishing | Failed, for example a file that crashes the worker |

On running out of GPU memory, the worker unloads idle models and tries once more.
