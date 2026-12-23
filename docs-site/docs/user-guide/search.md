---
sidebar_position: 9
---

# Search by description

Find recordings by describing a sound. The **Search** page has two modes.

## Describe

Type a description, such as "A dog barks near traffic.", and optionally pick a collection. Results are
recordings with the time ranges that match.

- Only recordings analyzed with **Search by description** are found. That step needs a GPU.
- Write queries in English, in sentence case.

## Clip

Give a clip of up to 60 seconds. This finds the same audio, even when re-encoded or noisy. It does not find a new
take of the same words or music. See [Clips and duplicates](./clips-and-duplicates.md).

## Similar audio

Pick a range in the workbench and choose **Similar** to find audio that sounds like it.

> Screenshot pending: the Search page with results.

## If a search fails

A text query is turned into a vector by the query worker. If it does not answer within `SEARCH_TIMEOUT_S`
seconds, the search fails. Check `./openaudio.sh health`.
