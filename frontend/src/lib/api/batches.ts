/** Sends `ids` in runs of at most `size` (the server's bound) and adds up the answers. */
export async function inBatches(
  ids: string[],
  size: number,
  send: (run: string[]) => Promise<number>
): Promise<number> {
  let total = 0;
  for (let at = 0; at < ids.length; at += size) total += await send(ids.slice(at, at + size));
  return total;
}
