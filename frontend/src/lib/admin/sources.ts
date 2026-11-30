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
