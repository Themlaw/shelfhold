import { beforeEach, describe, expect, it } from 'vitest';
import { setUiLanguage } from '#lib/i18n/index.ts';
import {
  attentionCount,
  healthSummary,
  healthSummaryMessage,
  holdsLibrary,
  sourceLabel,
  type HealthView
} from './healthPage.ts';

// The one classification of the health page, shared with the home panel (ENF-OBS-005): counted
// from the same entries the page lists, and said in one sentence.
const view = (over: Partial<HealthView> = {}): HealthView => ({
  sources: [{ pluginId: 'a', state: 'ok', code: null, action: null }],
  irreplaceable: { count: 0, heldUnits: 0, withoutKeptCopy: 0, singleCopy: 0, backupAgeDays: null },
  lostOriginals: [],
  backup: { lastOkAt: '2026-01-01T00:00:00Z', warnings: [] },
  withdrawalPending: { count: 0, action: null },
  kavitaAudit: [],
  writeAccess: [],
  destinations: [],
  hasKavita: false,
  stepsRemaining: null,
  libraryTypeChanges: [],
  unreadableWebhooks: [],
  relay: [],
  caches: [],
  jurisdiction: null,
  stats: { waitingStates: 0, unitsExported: 0, arrivalsPending: 0 },
  ...over
});

beforeEach(() => setUiLanguage('fr'));

describe('what a switched-off source and a library of imported books say', () => {
  // req: EF-SRC-014
  it('does not count a source that is switched off as unwell, nor as a point to see', () => {
    const off = view({ sources: [{ pluginId: 'gutenberg', state: 'off', code: null, action: null }] });
    expect(attentionCount(off)).toBe(0);
    expect(healthSummary(off)).toEqual({ level: 'ok', count: 0 });
  });

  // req: EF-BIB-031
  it('holds a library as soon as books were imported, whatever their origin', () => {
    expect(holdsLibrary(view())).toBe(false);
    const imported = view({
      irreplaceable: { count: 0, heldUnits: 17, withoutKeptCopy: 0, singleCopy: 0, backupAgeDays: null }
    });
    expect(holdsLibrary(imported)).toBe(true);
    expect(attentionCount({ ...imported, backup: { lastOkAt: null, warnings: [] } })).toBe(1); // no backup yet
  });
});

describe('health summary', () => {
  // req: ENF-OBS-005
  it('classifies: ok when nothing waits, attention when points wait, urgent when something is lost or down', () => {
    expect(healthSummary(view())).toEqual({ level: 'ok', count: 0 });
    expect(
      healthSummary(
        view({ backup: { lastOkAt: null, warnings: [] }, irreplaceable: { count: 2, heldUnits: 2, withoutKeptCopy: 0, singleCopy: 0, backupAgeDays: null } })
      )
    ).toEqual({ level: 'attention', count: 1 });
    expect(healthSummary(view({ withdrawalPending: { count: 3, action: null } }))).toEqual({ level: 'attention', count: 1 });
    expect(healthSummary(view({ lostOriginals: [{ code: 'c', subject: null, action: null }] }))).toEqual({ level: 'urgent', count: 1 });
    expect(healthSummary(view({ sources: [{ pluginId: 'a', state: 'degraded', code: null, action: null }] }))).toEqual({
      level: 'urgent',
      count: 1
    });
  });

  // req: ENF-OBS-005
  it('is no "everything works" while getting-started steps are missing', () => {
    const todo = healthSummary(view({ stepsRemaining: 3 }));
    expect(todo).toEqual({ level: 'todo', count: 3 });
    expect(healthSummaryMessage(todo)).toBe('Rien n’est cassé, mais 3 choses restent à faire.');
    expect(healthSummary(view({ stepsRemaining: 3, withdrawalPending: { count: 1, action: null } })).level).toBe('attention');
  });

  // req: ENF-OBS-005
  it('counts the points the page lists, and says the classification in one sentence', () => {
    const v = view({
      sources: [],
      withdrawalPending: { count: 2, action: null },
      caches: [{ kind: 'thumbnails', entries: 1, usedBytes: 2, quotaBytes: 1, quotaEntries: null, over: true }]
    });
    expect(attentionCount(v)).toBe(2); // one withdrawal, one cache over quota: no source is no alarm
    expect(healthSummaryMessage(healthSummary(v))).toBe('Rien n’est cassé, 2 points à voir.');
    expect(healthSummaryMessage({ level: 'ok', count: 0 })).toBe('Tout fonctionne.');
    expect(healthSummaryMessage({ level: 'urgent', count: 1 })).toBe('Problème urgent\u202f: 1 point à traiter.');
  });
});

describe('a new instance is not an alarm', () => {
  const fresh = (over: Partial<HealthView> = {}) =>
    view({
      sources: [],
      backup: { lastOkAt: null, warnings: [{ code: 'backup_not_configured', subject: null, action: null }] },
      jurisdiction: { country: 'FR', confirmed: false, action: null },
      stepsRemaining: 7,
      ...over
    });

  // req: ENF-OBS-005, EF-UX-001
  it('counts nothing for what is simply not set up yet while nothing is held', () => {
    expect(holdsLibrary(fresh())).toBe(false);
    expect(attentionCount(fresh())).toBe(0); // no alarm...
    expect(healthSummary(fresh())).toEqual({ level: 'todo', count: 7 }); // ...but not "everything works" either
  });

  // req: ENF-OBS-005
  it('counts the missing backup and the unconfirmed country once there is something to save', () => {
    const held = fresh({ stats: { waitingStates: 0, unitsExported: 4, arrivalsPending: 0 } });
    expect(holdsLibrary(held)).toBe(true);
    expect(attentionCount(held)).toBe(2);
  });

  // req: ENF-OBS-005
  it('counts what is specific to Kavita only when a Kavita is connected', () => {
    const audit = [{ code: 'child_exposure', subject: 'T1', action: null }];
    expect(attentionCount(view({ kavitaAudit: audit, libraryTypeChanges: audit }))).toBe(0);
    expect(attentionCount(view({ kavitaAudit: audit, libraryTypeChanges: audit, hasKavita: true }))).toBe(2);
  });

  // req: ENF-OBS-005
  it('counts a refused write of a destination whatever the reader', () => {
    const refused = [{ code: 'permission_denied', subject: 'S1', action: null, destinationId: 'T1' }];
    expect(attentionCount(view({ writeAccess: refused }))).toBe(1);
  });

  // req: EF-UX-001
  it('names a source with a capital and spaces', () => {
    expect(sourceLabel('standard-ebooks')).toBe('Standard ebooks');
    expect(sourceLabel('gutenberg')).toBe('Gutenberg');
  });
});
