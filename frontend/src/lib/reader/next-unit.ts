// « Next chapter »: the unit that follows the one being read, in the reading order of its edition.
// Asked only when the reader reaches the end of a chapter, never before.
import { editionUnits } from '#lib/api/index.ts';
import type { EditionUnitOut } from '#lib/api/types.gen.ts';

const PAGE_SIZE = 50;
/** A bound, so that an edition of thousands of units never turns into a loop of requests. */
const MAX_PAGES = 40;

/** The identifier of the next readable unit after `current`; `null` when it is the last one;
 * `undefined` when that cannot be known (a list that cannot be read, a unit the list does not hold). */
export async function nextReadableUnit(
  editionId: string,
  current: string,
  list: typeof editionUnits = editionUnits
): Promise<string | null | undefined> {
  const seen: EditionUnitOut[] = [];
  let total = Infinity;
  for (let page = 0; page < MAX_PAGES && seen.length < total; page += 1) {
    let items: EditionUnitOut[];
    try {
      const { data } = await list({ path: { edition_id: editionId }, query: { limit: PAGE_SIZE, offset: page * PAGE_SIZE } });
      if (!data) return undefined;
      items = data.items;
      total = data.total;
    } catch {
      return undefined;
    }
    if (items.length === 0) break;
    seen.push(...items);
    const at = seen.findIndex((unit) => unit.id === current);
    if (at < 0) continue;
    const next = seen.slice(at + 1).find((unit) => unit.readable);
    if (next) return next.id;
    // nothing readable after it in what was read: the rest of the list may hold it
  }
  return seen.some((unit) => unit.id === current) ? null : undefined;
}
