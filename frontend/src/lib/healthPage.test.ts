import { beforeEach, describe, expect, it } from 'vitest';
import { setUiLanguage } from '#lib/i18n/index.ts';
import { attentionCount, healthSummary, healthSummaryMessage, type HealthView } from './healthPage.ts';

// The one classification of the health page, shared with the home panel (ENF-OBS-005): counted
// from the same entries the page lists, and said in one sentence.
const view = (over: Partial<HealthView> = {}): HealthView => ({
  sources: [{ pluginId: 'a', state: 'ok', code: null, action: null }],
  irreplaceable: { count: 0, withoutKeptCopy: 0, singleCopy: 0, backupAgeDays: null },
  lostOriginals: [],
  backup: { lastOkAt: '2026-01-01T00:00:00Z', warnings: [] },
  withdrawalPending: { count: 0, action: null },
  kavitaAudit: [],
  libraryTypeChanges: [],
  unreadableWebhooks: [],
  relay: [],
  caches: [],
  jurisdiction: null,
  stats: { waitingStates: 0, unitsExported: 0, arrivalsPending: 0 },
  ...over
});

beforeEach(() => setUiLanguage('fr'));

describe('health summary', () => {
  // req: ENF-OBS-005
  it('classifies: ok when nothing waits, attention when points wait, urgent when something is lost or down', () => {
    expect(healthSummary(view())).toEqual({ level: 'ok', count: 0 });
    expect(healthSummary(view({ backup: { lastOkAt: null, warnings: [] } }))).toEqual({ level: 'attention', count: 1 });
    expect(healthSummary(view({ withdrawalPending: { count: 3, action: null } }))).toEqual({ level: 'attention', count: 1 });
    expect(healthSummary(view({ lostOriginals: [{ code: 'c', subject: null, action: null }] }))).toEqual({ level: 'urgent', count: 1 });
    expect(healthSummary(view({ sources: [{ pluginId: 'a', state: 'degraded', code: null, action: null }] }))).toEqual({
      level: 'urgent',
      count: 1
    });
  });

  // req: ENF-OBS-005
  it('counts the points the page lists, and says the classification in one sentence', () => {
    const v = view({
      sources: [],
      withdrawalPending: { count: 2, action: null },
      caches: [{ kind: 'thumbnails', entries: 1, usedBytes: 2, quotaBytes: 1, quotaEntries: null, over: true }]
    });
    expect(attentionCount(v)).toBe(3); // no source, one withdrawal, one cache over quota
    expect(healthSummaryMessage(healthSummary(v))).toBe('Tout fonctionne, 3 points à voir.');
    expect(healthSummaryMessage({ level: 'ok', count: 0 })).toBe('Tout fonctionne.');
    expect(healthSummaryMessage({ level: 'urgent', count: 1 })).toBe('Problème urgent\u202f: 1 point à traiter.');
  });
});
