// The Health page (ENF-OBS-005, EF-INT-025) as the screens read it. The server types its nested
// documents loosely, so each one is narrowed here, field by field: an entry that does not have the
// expected shape is dropped, never displayed half-way. Nothing in a document is a secret or a path.
import type { HealthPageOut } from '#lib/api/types.gen.ts';
import { t } from '#lib/i18n/index.ts';

export interface HealthAction {
  command: string;
  reserved: boolean;
  text: string;
}

export interface SourceEntry {
  pluginId: string;
  state: 'ok' | 'paused' | 'degraded' | 'off';
  code: string | null;
  action: HealthAction | null;
}

export interface Entry {
  code: string;
  subject: string | null;
  action: HealthAction | null;
}

/** A reader or a folder Shelfhold is connected to (a destination): what its kind is and the name
 * the administrator gave it. */
export interface DestinationEntry {
  id: string;
  kind: string;
  name: string;
}

/** A destination whose folder refused a write: not an account of a reader, a fact of the disk. */
export interface WriteAccessEntry extends Entry {
  destinationId: string | null;
}

/** A warning of the relay with the e-readers: its closed code, what it is about and how many. */
export interface RelayEntry {
  code: string;
  subject: string | null; // an Edition (page map) or a device token's public identifier (kosync)
  count: number;
}

/** A derived cache of the library: its use, its quota and whether it is over (EF-BIB-018). */
export interface CacheEntryView {
  kind: 'thumbnails' | 'renditions' | 'web_responses' | 'metadata';
  entries: number;
  usedBytes: number | null; // null when the bodies are not sized by the database
  quotaBytes: number | null; // null when the quota is counted in rows
  quotaEntries: number | null;
  over: boolean;
}

export interface HealthView {
  sources: SourceEntry[];
  irreplaceable: {
    count: number;
    /** every book the library holds, whatever came with it */
    heldUnits: number;
    withoutKeptCopy: number;
    singleCopy: number;
    backupAgeDays: number | null;
  };
  lostOriginals: Entry[];
  backup: { lastOkAt: string | null; warnings: Entry[] };
  withdrawalPending: { count: number; action: HealthAction | null };
  kavitaAudit: Entry[];
  writeAccess: WriteAccessEntry[];
  destinations: DestinationEntry[];
  /** whether a Kavita is connected: what is specific to it is shown only then */
  hasKavita: boolean;
  /** the steps of the getting-started list still to do; null when the server did not say */
  stepsRemaining: number | null;
  libraryTypeChanges: Entry[];
  unreadableWebhooks: Entry[];
  relay: RelayEntry[];
  caches: CacheEntryView[];
  jurisdiction: { country: string; confirmed: boolean; action: HealthAction | null } | null;
  stats: { waitingStates: number; unitsExported: number; arrivalsPending: number };
}

type Doc = Record<string, unknown>;

const isDoc = (value: unknown): value is Doc =>
  value !== null && typeof value === 'object' && !Array.isArray(value);
const str = (value: unknown): string | null => (typeof value === 'string' && value ? value : null);
const num = (value: unknown): number => (typeof value === 'number' && Number.isFinite(value) ? value : 0);
const docs = (value: unknown): Doc[] => (Array.isArray(value) ? value.filter(isDoc) : []);

function action(value: unknown): HealthAction | null {
  if (!isDoc(value)) return null;
  const command = str(value.command);
  if (command === null) return null;
  return { command, reserved: value.reserved === true, text: str(value.text) ?? '' };
}

function entries(value: unknown): Entry[] {
  const found: Entry[] = [];
  for (const doc of docs(value)) {
    const code = str(doc.code);
    if (code !== null) found.push({ code, subject: str(doc.subject), action: action(doc.action) });
  }
  return found;
}

const STATES = ['ok', 'paused', 'degraded', 'off'] as const;

function sources(value: HealthPageOut['sources']): SourceEntry[] {
  const found: SourceEntry[] = [];
  for (const source of value) {
    const state = STATES.find((s) => s === source.state);
    if (state === undefined) continue;
    found.push({
      pluginId: source.plugin_id,
      state,
      code: source.code ?? null,
      action: action(source.action)
    });
  }
  return found;
}

function destinations(value: unknown): DestinationEntry[] {
  const found: DestinationEntry[] = [];
  for (const doc of docs(value)) {
    const id = str(doc.id);
    const kind = str(doc.kind);
    if (id !== null && kind !== null) found.push({ id, kind, name: str(doc.name) ?? kind });
  }
  return found;
}

function writeAccess(value: unknown): WriteAccessEntry[] {
  const found: WriteAccessEntry[] = [];
  for (const doc of docs(value)) {
    const code = str(doc.code);
    if (code !== null) {
      found.push({
        code,
        subject: str(doc.subject),
        action: action(doc.action),
        destinationId: str(doc.destination_id)
      });
    }
  }
  return found;
}

function relay(page: HealthPageOut, kavita: boolean): RelayEntry[] {
  const found: RelayEntry[] = [];
  // the page map is what Shelfhold sends to Kavita: nothing to say when no Kavita is connected
  for (const doc of kavita ? docs(page.page_map_warnings) : docs(page.page_map_warnings).filter((d) => str(d.code)?.startsWith('page'))) {
    const code = str(doc.code);
    if (code !== null) found.push({ code, subject: str(doc.subject), count: num(doc.chapters) });
  }
  for (const doc of docs(page.kosync_unknown)) {
    const code = str(doc.code);
    if (code !== null) found.push({ code, subject: str(doc.token), count: num(doc.count) });
  }
  return found;
}

const CACHE_KINDS = ['thumbnails', 'renditions', 'web_responses', 'metadata'] as const;

function caches(value: unknown): CacheEntryView[] {
  const found: CacheEntryView[] = [];
  for (const doc of docs(value)) {
    const kind = CACHE_KINDS.find((k) => k === doc.kind);
    if (kind === undefined) continue;
    found.push({
      kind,
      entries: num(doc.entries),
      usedBytes: typeof doc.used_bytes === 'number' ? doc.used_bytes : null,
      quotaBytes: typeof doc.quota_bytes === 'number' ? doc.quota_bytes : null,
      quotaEntries: typeof doc.quota_entries === 'number' ? doc.quota_entries : null,
      over: doc.over === true
    });
  }
  return found;
}

export function healthView(page: HealthPageOut): HealthView {
  const irreplaceable = page.irreplaceable;
  const store = isDoc(irreplaceable.store_backup) ? irreplaceable.store_backup : {};
  const waiting = isDoc(page.stats.human_interventions) ? page.stats.human_interventions : {};
  const jurisdiction = page.jurisdiction;
  const connected = destinations(page.destinations);
  const hasKavita = connected.some((d) => d.kind === 'kavita');
  const remaining = page.getting_started?.remaining;
  return {
    sources: sources(page.sources),
    irreplaceable: {
      count: num(irreplaceable.count),
      heldUnits: num(irreplaceable.held_units),
      withoutKeptCopy: num(irreplaceable.without_kept_copy),
      singleCopy: num(irreplaceable.single_copy),
      backupAgeDays: typeof store.age_days === 'number' ? store.age_days : null
    },
    lostOriginals: entries(page.lost_originals),
    backup: { lastOkAt: str(page.backup.last_ok_at), warnings: entries(page.backup.warnings) },
    withdrawalPending: {
      count: num(page.withdrawal_pending.count),
      action: action(page.withdrawal_pending.action)
    },
    kavitaAudit: entries(page.kavita_audit),
    writeAccess: writeAccess(page.write_access),
    destinations: connected,
    hasKavita,
    stepsRemaining: typeof remaining === 'number' ? remaining : null,
    libraryTypeChanges: entries(page.library_type_changes),
    unreadableWebhooks: entries(page.unreadable_webhooks),
    relay: relay(page, hasKavita),
    caches: caches(page.caches),
    jurisdiction:
      jurisdiction !== null && str(jurisdiction.country) !== null
        ? {
            country: str(jurisdiction.country) ?? '',
            confirmed: jurisdiction.confirmed === true,
            action: action(jurisdiction.action)
          }
        : null,
    stats: {
      waitingStates: Object.values(waiting).reduce<number>((sum, n) => sum + num(n), 0),
      unitsExported: num(page.stats.units_exported),
      arrivalsPending: num(page.stats.arrivals_pending)
    }
  };
}

/** Whether the instance holds anything worth saving: a chapter nothing else can give back, or a
 * file already sent to a reader. A new instance holds nothing: no backup is missing yet. */
export function holdsLibrary(view: HealthView): boolean {
  return view.irreplaceable.count > 0 || view.irreplaceable.heldUnits > 0 || view.stats.unitsExported > 0;
}

/** A source switched off is neither well nor unwell: it is only off. */
export const isUnwell = (source: SourceEntry): boolean => source.state === 'paused' || source.state === 'degraded';

/** How many points ask for the administrator, counted from the entries the server gave. What a
 * new instance has not set up yet (no source, no backup, no country) is the checklist's matter,
 * not an alarm: a backup is missing only once there is something to save, and no source at all is
 * never one. What is specific to a reader is counted only when that reader is connected. */
export function attentionCount(view: HealthView): number {
  const backupMissing = !view.backup.lastOkAt && view.backup.warnings.length === 0;
  const unsetBackup = (entry: Entry) => entry.code === 'backup_not_configured' && !holdsLibrary(view);
  return (
    view.sources.filter(isUnwell).length +
    view.lostOriginals.length +
    view.backup.warnings.filter((w) => !unsetBackup(w)).length +
    (backupMissing && holdsLibrary(view) ? 1 : 0) +
    (view.hasKavita ? view.kavitaAudit.length : 0) +
    view.writeAccess.length +
    view.unreadableWebhooks.length +
    (view.hasKavita ? view.libraryTypeChanges.length : 0) +
    view.caches.filter((c) => c.over).length +
    (view.withdrawalPending.count > 0 ? 1 : 0) +
    (view.jurisdiction && !view.jurisdiction.confirmed && holdsLibrary(view) ? 1 : 0)
  );
}

/** A name to read for a source key (`gutenberg`, `standard-ebooks`): the key itself would do for a
 * machine, a person reads it with a capital and spaces. */
export function sourceLabel(pluginId: string): string {
  const words = pluginId.replace(/[-_]+/g, ' ').trim();
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : pluginId;
}

export type HealthSummary = { level: 'ok' | 'todo' | 'attention' | 'urgent'; count: number };

/** The one classification of the health page, shared by every screen that shows it (the page
 * itself and the home panel): `urgent` when something is already broken or lost (an original
 * file lost, a source down), `attention` when points wait, `todo` when nothing is wrong but
 * getting-started steps are not done (it is never "everything works" then), `ok` otherwise. */
export function healthSummary(view: HealthView): HealthSummary {
  const count = attentionCount(view);
  const urgent = view.lostOriginals.length > 0 || view.sources.some((s) => s.state === 'degraded');
  const left = view.stepsRemaining ?? 0;
  if (count === 0 && left > 0) return { level: 'todo', count: left };
  return { level: count === 0 ? 'ok' : urgent ? 'urgent' : 'attention', count };
}

/** The one sentence that says the classification, in the language of the interface. */
export function healthSummaryMessage(summary: HealthSummary): string {
  if (summary.level === 'ok') return t('health_page.summary_ok');
  if (summary.level === 'todo') return t('health_page.summary_todo', { count: summary.count });
  if (summary.level === 'urgent') return t('health_page.summary_urgent', { count: summary.count });
  return t('health_page.summary_attention', { count: summary.count });
}
