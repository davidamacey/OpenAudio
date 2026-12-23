// @vitest-environment jsdom
import { describe, expect, it, vi } from 'vitest';
import { listReview } from '#lib/api/annotations.js';
import { ApiError } from '#lib/api/client.js';
import type { ReviewItem } from '#lib/api/models.js';
import { annotation } from '#lib/test/fixtures.js';
import { mountUi } from '#lib/test/mountUi.js';
import Page from './+page.svelte';

vi.mock('#lib/api/annotations.js');
// jsdom has no scrolling; the list keeps its current row in view.
Element.prototype.scrollIntoView = () => {};

const item = (id: string, label: string): ReviewItem => ({
  annotation: annotation(id, { label }),
  recording: { id: 'r1', name: 'take' },
});

describe('Review page', () => {
  // A cursor names the last row shown; deleting that row makes the server refuse it.
  it('reads the list again when the row the cursor names has been deleted', async () => {
    vi.mocked(listReview)
      .mockResolvedValueOnce({ items: [item('a', 'first')], next_cursor: 'gone' })
      .mockRejectedValueOnce(new ApiError('the cursor is not valid', 400, 'bad_cursor'))
      .mockResolvedValueOnce({ items: [item('b', 'second')], next_cursor: null });
    const page = mountUi(Page);
    const more = await vi.waitFor(() => {
      const button = [...page.querySelectorAll('button')].find(
        (b) => b.textContent?.trim() === 'Load more'
      );
      expect(button).toBeDefined();
      return button!;
    });
    more.click();
    await vi.waitFor(() => expect(page.textContent).toContain('second'));
    expect(page.textContent).not.toContain('first');
    expect(page.textContent).not.toContain('the cursor is not valid');
    expect(listReview).toHaveBeenLastCalledWith(expect.objectContaining({ cursor: undefined }));
  });
});
