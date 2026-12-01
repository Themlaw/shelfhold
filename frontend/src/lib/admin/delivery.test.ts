import { describe, expect, it } from 'vitest';
import { deliveryResult } from './delivery.ts';

const facts = (sent: number, held: number) => ({ sent, waiting: 0, held });

describe('what "send now" came to', () => {
  // req: EF-UX-001
  it('counts the files sent since the click', () => {
    expect(deliveryResult(facts(2, 9), facts(5, 9), false)).toEqual({ kind: 'sent', count: 3 });
  });

  // req: EF-UX-001
  it('says nothing yet while a send may still come, then says why nothing was sent', () => {
    expect(deliveryResult(facts(0, 4), facts(0, 4), false)).toBeNull();
    expect(deliveryResult(facts(0, 0), facts(0, 0), true)).toEqual({ kind: 'nothing_empty' });
    expect(deliveryResult(facts(4, 4), facts(4, 4), true)).toEqual({ kind: 'nothing_new' });
  });
});
