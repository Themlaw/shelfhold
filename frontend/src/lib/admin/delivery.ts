// What "send now" came to, in one fact the administrator can read: the number of files the
// reader got since the click. The server runs the send on its next pass and keeps no per-click
// report, so the screen compares what the Health page counted before and after, for a bounded time.

export interface DeliveryFacts {
  /** files sent to the readers (the Health page's own count) */
  sent: number;
  /** files that wait for the reader to index them */
  waiting: number;
  /** books the library holds, whatever shelf they are on */
  held: number;
}

export type DeliveryResult =
  | { kind: 'sent'; count: number }
  | { kind: 'nothing_empty' } // the library holds no downloaded book at all
  | { kind: 'nothing_new' }; // books exist, none was left to send

/** The outcome, or `null` while a send may still be coming. A count that moves is not an answer:
 * the files arrive a few at a time, so the figure is given once two readings in a row are equal
 * (`previous` is the count of the reading before this one), or when the follow-up time is over. */
export function deliveryResult(
  before: DeliveryFacts,
  after: DeliveryFacts,
  over: boolean,
  previous: number | null = null
): DeliveryResult | null {
  const count = after.sent - before.sent;
  if (count > 0) return over || previous === after.sent ? { kind: 'sent', count } : null;
  if (!over) return null;
  return after.held === 0 ? { kind: 'nothing_empty' } : { kind: 'nothing_new' };
}

export const FOLLOW_EVERY_MS = 5000;
export const FOLLOW_TIMES = 18; // one minute and a half after the pass starts (it starts within a minute)

/** Files written but never seen by the reader after this long: it is not a queue, it is a folder
 * the reader does not see (a scan takes minutes, not an hour). */
export const STUCK_AFTER_S = 3600;

export function isStuck(waiting: number, oldestWaitS: number | null): boolean {
  return waiting > 0 && oldestWaitS !== null && oldestWaitS >= STUCK_AFTER_S;
}
