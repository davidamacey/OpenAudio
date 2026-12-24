---
sidebar_position: 14
---

# Speakers and people

A **speaker** belongs to one recording. A **person** (identity) links speakers across recordings.

## In a recording

The **Speakers** tab lists the speakers with their talk time. You can:

- rename a speaker;
- hear them;
- link them to a person, or create a **New person**;
- press **Find matches** to look for the same voice in other recordings;
- merge one speaker into another when a model split one voice in two;
- **Export voice clips**.

A merge keeps the name and the link of the speaker you merge into. If that one has neither, it gets those of the
other. The voiceprint is the one of the newest analysis.

> Screenshot pending: the Speakers tab.

### After another analysis

A new speaker analysis carries each name, link and edit over to the speaker who talks at the same times. Two things
can happen that the job then lists, with the speaker's name:

- **Nobody talks at those times any more.** The speaker stays in the list with the name, the link and the old
  voiceprint, and the tab says that they have no turns. Turns you made yourself stay with them. Merge them into the
  speaker who talks now, or press **Remove**.
- **The speaker is now two.** The name and the link stay with the one who shares most of the turns; the other is new.

A speaker without a name, a link or an edit of yours is replaced.

## Across recordings

The **Speakers** page lists people. Create, search, open, merge and delete them there.

[Collections](./collections.md) can group speakers across all their recordings. Groups get names such as
"Person 1" that you can change.

> Screenshot pending: the Speakers page.

A voice match is a similarity score from a model. Check it before you rely on it.

## Voices of an older model

Voices are only compared when the same model made their voiceprints. After a change of the speaker model, for example
to the audio engine, recordings from before are matched with each other but not with new ones.

The **Speakers** page then says how many recordings that is. Press **Analyze again** there to find their speakers
with the current model. Nothing is analysed until you press it, and a second press while it runs starts nothing new.
People, their names and notes, the links to their recordings and your own edits stay, as described in
[After another analysis](#after-another-analysis).
