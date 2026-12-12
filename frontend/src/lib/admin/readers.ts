// The readers (destinations) screens: which kinds there are, and the small helpers their forms share.
import { hasMessage, t, type MessageKey } from '#lib/i18n/index.ts';

export type ReaderKind = 'kavita' | 'komga' | 'cwa' | 'kobo' | 'native-folder' | 'none';

/** The kinds one form draws (`ReaderForm`): a folder, or a Komga. A Kavita has its own
 * conversation (`KavitaConnect`), and « none » adds nothing. */
export type FormKind = Exclude<ReaderKind, 'kavita' | 'none'>;

/** In the order they are offered: the ones that need a server first, then the folders, then "none". */
export const READER_KINDS: readonly ReaderKind[] = ['kavita', 'komga', 'cwa', 'kobo', 'native-folder', 'none'];

export const readerName = (kind: string): string =>
  (READER_KINDS as readonly string[]).includes(kind) ? t(`readers.kind.${kind}` as MessageKey) : kind;

/** What a reader is called on screen: a name that is only the kind in lower case (« kavita », the
 * default the server gave) reads as the kind's own label; a name the administrator chose stays. */
export const targetLabel = (target: { name: string; kind: string }): string =>
  target.name.trim().toLowerCase() === target.kind.toLowerCase() ? readerName(target.kind) : target.name;

/** One row of `GET /api/v1/targets`. */
export interface TargetRow {
  id: string;
  name: string;
  kind: string;
  partitioning: string;
  url: string | null;
  account: string | null;
  key_expires_at: string | null;
  waiting_state: string | null;
  version: string | null;
  roots: { local: string; remote: string }[];
  shelves: string[];
  shelf_books?: Record<string, number>;
  unshelved_books?: number;
}

/** Where a person creates the key in each server: the link the "Open" button points to, built from
 * the address they typed; null when it is not an address. */
export function openLink(base: string, kind: 'kavita' | 'komga'): string | null {
  let url: URL;
  try {
    url = new URL(base.trim());
  } catch {
    return null;
  }
  if (url.protocol !== 'http:' && url.protocol !== 'https:') return null;
  const root = url.href.replace(/\/+$/, '');
  return kind === 'kavita' ? `${root}/settings#clients` : `${root}/account/api-keys`;
}

/** "/library/depot=/cwa-ingest" into the one-row map of a folder destination; null when it is not
 * two absolute paths. */
export function folderMap(local: string, remote: string): { local: string; remote: string; mode: string }[] | null {
  const a = local.trim();
  const b = (remote.trim() || a);
  if (!a.startsWith('/') || !b.startsWith('/')) return null;
  return [{ local: a, remote: b, mode: 'rw' }];
}

/** The compose lines a Calibre-Web Automated needs to watch the folder Shelfhold writes to. */
export function cwaCompose(local: string): string {
  const folder = local.trim() || '/library/depot';
  return [
    'services:',
    '  shelfhold:',
    '    volumes:',
    `      - ./depot-cwa:${folder}`,
    '  calibre-web-automated:',
    '    volumes:',
    '      - ./depot-cwa:/cwa-book-ingest'
  ].join('\n');
}

/** What a reader is waiting on, in a few words; a state this screen does not know is "to check". */
export function waitingLabel(state: string): string {
  const key = `readers.waiting.${state}`;
  return hasMessage(key) ? t(key as MessageKey) : t('readers.waiting.unknown');
}
