// The sources screen and its forms: what the server says of each source, and the words the
// screens use for it. Nothing here decides who may do what: the server is the gate.
import { hasMessage, t, type MessageKey } from '#lib/i18n/index.ts';

export type SourceKind = 'service' | 'library' | 'catalog' | 'builtin' | 'module';
export type SourceState = 'ok' | 'degraded' | 'paused' | 'off' | 'not_loaded';

/** One row of `GET /api/v1/sources`. */
export interface SourceRow {
  key: string;
  kind: SourceKind;
  state: SourceState;
  code: string | null;
  since: string | null;
  loaded: boolean;
  active: boolean;
  family: boolean;
  family_proposed: boolean;
  reason: string | null;
  auth_mode: string | null;
  base_url: string | null;
  roles_unverified: boolean;
  has_settings: boolean;
  /** false: a required setting has no value yet (« à régler ») */
  configured: boolean;
}

/** One field of a source, as `GET /sources/{key}/settings` describes it. */
export interface SettingField {
  name: string;
  type: string;
  secret: boolean;
  title: string | null;
  enum: unknown[];
  default: unknown;
  minimum: number | null;
  maximum: number | null;
}

export interface SettingsOut {
  fields: SettingField[];
  values: Record<string, unknown>;
  secrets: Record<string, { set: boolean; fingerprint: string | null }>;
  cookies: { set: boolean; fingerprint: string | null };
  warnings: string[];
}

/** The free libraries Shelfhold ships (D13): the ones a child may be given to search. */
export const LIBRARIES = ['gutenberg', 'wikisource', 'standardebooks'] as const;

/** The address Suwayomi has on the Docker network of the compose file Shelfhold ships with: it
 * avoids the proxy, and the authentication placed in front of it. */
export const SUWAYOMI_DEFAULT_URL = 'http://suwayomi:4567';

/** The name a person knows a source by. */
export function sourceName(key: string): string {
  const named = `sources.name.${key}`;
  return hasMessage(named) ? t(named as MessageKey) : key;
}

export const stateLabel = (state: SourceState): string => t(`sources.state.${state}` as MessageKey);

export type StateTone = 'success' | 'warning' | 'danger' | 'neutral';
export const stateTone = (state: SourceState): StateTone =>
  state === 'ok' ? 'success' : state === 'degraded' ? 'danger' : state === 'paused' ? 'warning' : state === 'not_loaded' ? 'warning' : 'neutral';

/** What the state means and what to do, in a sentence. */
export function stateSentence(source: SourceRow): string {
  if (source.state === 'degraded' || source.state === 'paused') {
    const key = `sources.say.${source.state}.${source.code ?? ''}`;
    return hasMessage(key) ? t(key as MessageKey) : t(`sources.say.${source.state}` as MessageKey);
  }
  if (source.state === 'off') return t('sources.say.off');
  if (source.state === 'not_loaded') return t('sources.say.not_loaded');
  return t(`sources.say.ok.${source.kind}` as MessageKey);
}

/** The kinds of source Shelfhold knows in advance, in the order the catalogue shows them. The
 * free libraries and the OPDS catalogue are one kind (« OPDS »): the libraries live in its list. */
export const OPDS_KEY = 'opds';

/** A source of the kind « catalogue OPDS »: the first one is `opds`, the others `opds-<id>`. */
export const isCatalogueKey = (key: string): boolean => key === OPDS_KEY || /^opds-[0-9a-f]{8}$/.test(key);

/** One OPDS catalogue of the instance: what its owner gave, never a secret (only whether one is set). */
export interface CatalogueRow {
  key: string;
  label: string | null;
  base_url: string;
  auth: 'none' | 'basic' | 'api_key_header' | 'api_key_query' | 'api_key_path';
  username: string | null;
  secret_set: boolean;
  active: boolean;
  state: SourceState;
  code: string | null;
  since: string | null;
}

/** What the catalogue of kinds shows of one kind: its key, its state, and how many of its members
 * are on (the libraries and the catalogue of the OPDS kind, the source itself otherwise). */
export interface SourceType {
  key: string;
  state: SourceState | 'inactive';
  on: number;
  href: string;
}

/** The free libraries whose settings have to be given before they can be switched on. */
export const NEEDS_SETTINGS: readonly string[] = ['gutenberg'];

const isLibrary = (key: string): boolean => (LIBRARIES as readonly string[]).includes(key);
const WORSE: Record<string, number> = { degraded: 3, paused: 2, not_loaded: 1, ok: 0 };

/** The kinds of source, each inactive until the instance holds an active one. Suwayomi and OPDS
 * are always listed, whether the instance holds a row for them or not; any other kind the server
 * names (a connected service, a module) follows, the free libraries being folded into OPDS. */
export function sourceTypes(rows: readonly SourceRow[]): SourceType[] {
  const byKey = new Map(rows.map((row) => [row.key, row]));
  const types: SourceType[] = [];
  const suwayomi = byKey.get('suwayomi');
  types.push({
    key: 'suwayomi',
    state: suwayomi && suwayomi.active ? suwayomi.state : 'inactive',
    on: suwayomi?.active ? 1 : 0,
    href: '/sources/suwayomi'
  });
  const members = rows.filter((row) => isCatalogueKey(row.key) || isLibrary(row.key));
  const live = members.filter((row) => row.active && row.state !== 'off' && row.state !== 'not_loaded');
  const worst = live.reduce<SourceState | null>(
    (acc, row) => (acc === null || (WORSE[row.state] ?? 0) > (WORSE[acc] ?? 0) ? row.state : acc),
    null
  );
  types.push({
    key: OPDS_KEY,
    state: worst ?? 'inactive',
    on: live.length,
    href: '/sources/opds'
  });
  for (const row of rows) {
    if (row.key === 'suwayomi' || isCatalogueKey(row.key) || isLibrary(row.key)) continue;
    types.push({
      key: row.key,
      state: row.active ? row.state : 'inactive',
      on: row.active ? 1 : 0,
        href: `/sources/${encodeURIComponent(row.key)}`
    });
  }
  return types;
}

/** The name an OPDS catalogue goes by in the list: the name its owner gave, else its host. */
export function catalogueName(label: unknown, address: unknown): string {
  const given = typeof label === 'string' ? label.trim() : '';
  if (given) return given;
  try {
    return new URL(String(address)).host;
  } catch {
    return String(address ?? '');
  }
}
