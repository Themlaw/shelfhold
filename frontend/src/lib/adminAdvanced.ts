// What the security and advanced screens say about what the server answers (L6). The server
// decides every state; this file only turns its closed codes into the sentences the screens show,
// each with the next action, so that no code and no command is the main message.
import type { ConfigRow } from '#lib/api/types.gen.ts';
import { hasMessage, tOr, type MessageKey } from '#lib/i18n/index.ts';

/** The date written in the name of an archive (`shelfhold-backup-20261108T014000Z.tar.age`). */
export function archiveDate(name: string): Date | null {
  const found = /^shelfhold-backup-(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z\.tar\.age$/.exec(name);
  if (!found) return null;
  const [, year, month, day, hour, minute, second] = found.map(Number);
  const date = new Date(Date.UTC(year!, month! - 1, day, hour, minute, second));
  return Number.isNaN(date.getTime()) ? null : date;
}

/** The causes of a failed backup or check (a closed list of the server), each in its sentence. */
export const BACKUP_CAUSES: Readonly<Record<string, MessageKey>> = {
  interrupted: 'security.cause.interrupted',
  locked: 'security.cause.locked',
  passphrase_missing: 'security.cause.passphrase_missing',
  passphrase_invalid: 'security.cause.passphrase_invalid',
  passphrase_colocated: 'security.cause.passphrase_colocated',
  destination_missing: 'security.cause.destination_missing',
  destination_unavailable: 'security.cause.destination_unavailable',
  destination_not_distinct: 'security.cause.destination_not_distinct',
  no_room: 'security.cause.no_room',
  too_large: 'security.cause.too_large',
  busy: 'security.cause.busy',
  keyring_unavailable: 'security.cause.keyring_unavailable',
  database_error: 'security.cause.database_error',
  write_failed: 'security.cause.write_failed',
  verify_failed: 'security.cause.verify_failed',
  too_costly: 'security.cause.too_costly',
  damaged: 'security.cause.damaged'
};

export const causeText = (cause: string | null | undefined): MessageKey =>
  (cause && BACKUP_CAUSES[cause]) || 'security.cause.unknown';

/** What `shelfhold status` says about the backup, as a sentence and the next action. */
export const BACKUP_WARNINGS: Readonly<Record<string, { say: MessageKey; todo: MessageKey }>> = {
  backup_not_configured: { say: 'security.warn.not_configured', todo: 'security.warn.not_configured_todo' },
  backup_incomplete: { say: 'security.warn.incomplete', todo: 'security.warn.incomplete_todo' },
  backup_passphrase_colocated: { say: 'security.warn.colocated', todo: 'security.warn.colocated_todo' },
  backup_same_device: { say: 'security.warn.same_device', todo: 'security.warn.same_device_todo' },
  backup_stale: { say: 'security.warn.stale', todo: 'security.warn.stale_todo' }
};

/** The warnings of the keyring (`secrets status`), as a sentence and the next action. `export`
 * says the sentence is settled by exporting the keyring on this screen. */
export const KEYRING_WARNINGS: Readonly<
  Record<string, { say: MessageKey; todo: MessageKey; export?: boolean }>
> = {
  key_in_data: { say: 'security.keyring.key_in_data', todo: 'security.keyring.key_in_data_todo' },
  keyring_world_readable: { say: 'security.keyring.world_readable', todo: 'security.keyring.world_readable_todo' },
  keyring_absent: { say: 'security.keyring.absent', todo: 'security.keyring.absent_todo' },
  keyring_unreadable: { say: 'security.keyring.unreadable', todo: 'security.keyring.unreadable_todo' },
  rotation_incomplete: { say: 'security.keyring.rotation_incomplete', todo: 'security.keyring.rotation_incomplete_todo' },
  rows_on_retired_key: { say: 'security.keyring.retired_rows', todo: 'security.keyring.retired_rows_todo' },
  never_exported: { say: 'security.keyring.never_exported', todo: 'security.keyring.never_exported_todo', export: true },
  export_older_than_rotation: { say: 'security.keyring.export_old', todo: 'security.keyring.export_old_todo', export: true },
  tombstones_not_exported: { say: 'security.keyring.tombstones_not_exported', todo: 'security.keyring.tombstones_not_exported_todo', export: true },
  key_compromised: { say: 'security.keyring.compromised', todo: 'security.keyring.compromised_todo' },
  tombstone_kids_lost: { say: 'security.keyring.kids_lost', todo: 'security.keyring.kids_lost_todo' },
  tombstone_kid_missing: { say: 'security.keyring.kid_missing', todo: 'security.keyring.kid_missing_todo' }
};

/** The ISO 3166 codes the jurisdiction can be (the name is drawn from the browser's own list). */
export const COUNTRY_CODES: readonly string[] =
  `AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW`.split(' ');

export type CountryOption = { value: string; label: string };

/** The countries by name in `language`, sorted by that name; a browser that cannot name one shows
 * its code. */
export function countryOptions(language: string): CountryOption[] {
  let names: Intl.DisplayNames | null = null;
  try {
    names = new Intl.DisplayNames([language], { type: 'region' });
  } catch {
    names = null;
  }
  const label = (code: string): string => {
    try {
      return names?.of(code) ?? code;
    } catch {
      return code;
    }
  };
  return COUNTRY_CODES.map((code) => ({ value: code, label: `${label(code)} (${code})` })).sort((a, b) =>
    a.label.localeCompare(b.label, language)
  );
}

export type ConfigKind = 'secret' | 'boolean' | 'number' | 'choice' | 'list' | 'json' | 'text';

/** The choices of the settings that take one of a few words. */
export const CHOICES: Readonly<Record<string, readonly string[]>> = {
  'source.check_mode': ['always_on', 'piloted']
};

/** The settings that are a number whatever the type the server stores them in. */
const NUMBERS: ReadonlySet<string> = new Set(['export.missing_floor', 'export.missing_ratio', 'export.missing_ceiling']);

/** The control a setting is drawn with, from what the server answered (its value and default).
 * A folder map is a list of objects: it stays the JSON the server reads back. */
export function kindOf(row: Pick<ConfigRow, 'key' | 'value' | 'default' | 'secret'>): ConfigKind {
  if (row.secret) return 'secret';
  if (CHOICES[row.key]) return 'choice';
  if (NUMBERS.has(row.key)) return 'number';
  if (row.key.startsWith('path_map.')) return 'json';
  const sample = row.value ?? row.default;
  if (typeof sample === 'boolean') return 'boolean';
  if (typeof sample === 'number') return 'number';
  if (Array.isArray(sample)) return sample.every((item) => typeof item === 'string') ? 'list' : 'json';
  if (sample !== null && typeof sample === 'object') return 'json';
  return 'text';
}

/** The text a field shows for a value: a list is its items, one per comma; JSON stays JSON. */
export function shownValue(kind: ConfigKind, value: unknown): string {
  if (kind === 'list' && Array.isArray(value)) return value.join(', ');
  if (kind === 'json') return JSON.stringify(value ?? []);
  if (typeof value === 'string') return value;
  return value == null ? '' : String(value);
}

/** The sections of the settings: the folder maps of the destinations are one group of their own. */
export type ConfigGroup = 'instance' | 'sources' | 'checks' | 'paths' | 'other';

const GROUPS: Readonly<Record<string, ConfigGroup>> = {
  public_url: 'instance',
  'instance.jurisdiction': 'instance',
  'maintenance.window': 'instance',
  'notify.urls': 'instance',
  'source.check_mode': 'sources',
  'source.read_state_owner': 'sources',
  'export.missing_floor': 'checks',
  'export.missing_ratio': 'checks',
  'export.missing_ceiling': 'checks'
};

export function groupOf(key: string): ConfigGroup {
  if (key.startsWith('path_map.')) return 'paths';
  return GROUPS[key] ?? 'other';
}

/** A human label for a setting: its own, the one of a folder map with the destination's name, or
 * (a setting this release has no words for) the key itself. */
export function labelOf(key: string): string {
  if (key.startsWith('path_map.')) return `${tOr('settings.label.path_map', 'path_map')} (${key.slice('path_map.'.length)})`;
  return tOr(`settings.label.${key}`, key);
}

export const helpOf = (key: string): string | undefined => {
  const id = key.startsWith('path_map.') ? 'settings.help.path_map' : `settings.help.${key}`;
  return hasMessage(id) ? tOr(id, '') : undefined;
};

/** Why a value is not worth sending, in a sentence, or null. The server decides in the end; this
 * only spares a round trip for what cannot be right. */
export function refusal(key: string, kind: ConfigKind, text: string): MessageKey | null {
  if (kind === 'json') {
    try {
      JSON.parse(text);
      return null;
    } catch {
      return 'rawsettings.invalid.json';
    }
  }
  if (kind === 'number') {
    const value = Number(text);
    if (text.trim() === '' || !Number.isFinite(value)) return 'rawsettings.invalid.number';
    if (key.endsWith('_floor') || key.endsWith('_ceiling')) {
      return Number.isInteger(value) && value >= 1 ? null : 'rawsettings.invalid.whole';
    }
    if (key.endsWith('_ratio')) return value > 0 && value <= 1 ? null : 'rawsettings.invalid.share';
  }
  return null;
}
