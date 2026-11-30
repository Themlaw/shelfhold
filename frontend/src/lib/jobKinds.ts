// The name of a background job, in words: never the internal code (`ops.disk_check`,
// `reconcile.hash`). One place for the queue, the history and the advanced settings, so that a job
// nobody wrote a sentence for still reads as a sentence.
import { hasMessage, t } from '#lib/i18n/index.ts';

/** What the job is called: its own words, else the queue's, else a generic one. */
export function jobKindLabel(kind: string): string {
  for (const key of [`jobs.kind.${kind}`, `queue.kind.${kind}`]) if (hasMessage(key)) return t(key);
  return t('jobs.kind.other');
}

/** One sentence on what the job does, or null when none was written. */
export function jobKindHelp(kind: string): string | null {
  const key = `jobs.help.${kind}`;
  return hasMessage(key) ? t(key) : null;
}
