/** How the kinds of shared audio read, from this recording's side. */
import type { MatchKind } from './api/models';

export const MATCH_KIND: Record<MatchKind, { label: string; chip: string }> = {
  duplicate: { label: 'Duplicate', chip: 'chip-warn' },
  contains: { label: 'Contains it', chip: 'chip-accent' },
  contained_in: { label: 'Part of it', chip: 'chip-accent' },
  overlap: { label: 'Shares a stretch', chip: '' },
};
