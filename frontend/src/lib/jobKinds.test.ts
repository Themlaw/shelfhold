import { beforeEach, describe, expect, it } from 'vitest';

import { setUiLanguage } from '#lib/i18n/index.ts';
import { jobKindHelp, jobKindLabel } from './jobKinds.ts';

// The kinds the server registers (`pools.register` and the periodic jobs): none may reach the
// screen as its code.
const KINDS = [
  'acquire.run', 'backup.run', 'backup.verify', 'destination.remove', 'export.apply', 'export.relations',
  'export.run', 'follow.cycle', 'import.scan', 'intents.prune', 'integrity_rolling', 'library.bulk_rate',
  'library.safeguard', 'ops.disk_check', 'progress.sync', 'read_state.push', 'reconcile.cycle',
  'reconcile.hash', 'retention.caches', 'retention.early_purge', 'retention.expire', 'retention.recycle',
  'sqlite_optimize', 'store.index', 'store.keep_catchup', 'target.access_audit', 'target.detach',
  'target.key_expiry', 'target.komga_audit', 'target.library_type_check', 'target.major_update_replay',
  'team.switch', 'thumbnail_catchup', 'thumbnail_gc', 'vacuum_monthly', 'wal_checkpoint'
];

beforeEach(() => setUiLanguage('fr'));

describe('job names', () => {
  // req: EF-UX-009
  it('says every job the server runs in words, never as its code', () => {
    for (const kind of KINDS) {
      const label = jobKindLabel(kind);
      expect(label, kind).not.toBe(kind);
      expect(label, kind).not.toMatch(/[a-z]_[a-z]|[a-z]\.[a-z]/);
    }
    expect(jobKindLabel('ops.disk_check')).toBe("Contrôle de l'espace disque");
    expect(jobKindLabel('reconcile.hash')).toBe('Vérification des empreintes des fichiers');
  });

  // req: EF-UX-009
  it('falls back to a generic sentence for a job nobody named, and explains the periodic ones', () => {
    expect(jobKindLabel('brand.new_kind')).toBe('Tâche interne');
    expect(jobKindHelp('brand.new_kind')).toBeNull();
    expect(jobKindHelp('import.scan')).toMatch(/dossier d'import/);
  });
});
