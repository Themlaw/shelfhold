import { describe, expect, it, vi } from 'vitest';
import { nextReadableUnit } from './next-unit.ts';

const unit = (id: string, readable = true) => ({ id, readable });
const lister = (all: ReturnType<typeof unit>[]) =>
  vi.fn(async ({ query }: { query: { limit: number; offset: number } }) => ({
    data: { total: all.length, items: all.slice(query.offset, query.offset + query.limit) }
  }));

describe('the chapter that follows', () => {
  // req: EF-LEC-011
  it('is the next readable unit, the ones that cannot be opened passed', async () => {
    const list = lister([unit('a'), unit('b', false), unit('c')]);
    expect(await nextReadableUnit('E', 'a', list as never)).toBe('c');
  });

  // req: EF-LEC-011
  it('is looked for on the following pages of a long list', async () => {
    const all = Array.from({ length: 120 }, (_, n) => unit(`u${n}`));
    const list = lister(all);
    expect(await nextReadableUnit('E', 'u49', list as never)).toBe('u50');
    expect(list).toHaveBeenCalledTimes(2);
  });

  // req: EF-LEC-011
  it('is null after the last unit, and unknown (undefined) for an unknown unit or a list that cannot be read', async () => {
    expect(await nextReadableUnit('E', 'b', lister([unit('a'), unit('b')]) as never)).toBeNull();
    expect(await nextReadableUnit('E', 'x', lister([unit('a')]) as never)).toBeUndefined();
    expect(await nextReadableUnit('E', 'a', (async () => ({ data: undefined })) as never)).toBeUndefined();
    expect(await nextReadableUnit('E', 'a', (async () => { throw new Error('offline'); }) as never)).toBeUndefined();
  });
});
