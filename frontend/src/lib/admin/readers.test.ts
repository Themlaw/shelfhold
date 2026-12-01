import { describe, expect, it } from 'vitest';
import { cwaCompose, folderMap, openLink, readerName, targetLabel, waitingLabel } from './readers.ts';
import { sourceName, stateTone } from './sources.ts';

describe('readers helpers', () => {
  // req: EF-UX-001
  it('builds the page where a key is made from the address typed, in Kavita and in Komga', () => {
    expect(openLink('http://kavita:5000/', 'kavita')).toBe('http://kavita:5000/settings#clients');
    expect(openLink(' https://k.example/komga ', 'komga')).toBe('https://k.example/komga/account/api-keys');
    expect(openLink('kavita', 'kavita')).toBeNull();
    expect(openLink('javascript:alert(1)', 'kavita')).toBeNull();
  });

  // req: EF-UX-001
  it('turns two absolute paths into a one-row map and refuses the others', () => {
    expect(folderMap('/library/depot', '')).toEqual([{ local: '/library/depot', remote: '/library/depot', mode: 'rw' }]);
    expect(folderMap('/a', '/b')).toEqual([{ local: '/a', remote: '/b', mode: 'rw' }]);
    expect(folderMap('depot', '/b')).toBeNull();
    expect(folderMap('/a', 'b')).toBeNull();
  });

  // req: EF-UX-001
  it('shows the compose block of the ingestion folder', () => {
    expect(cwaCompose('/library/depot')).toContain('./depot-cwa:/library/depot');
    expect(cwaCompose('')).toContain('/library/depot');
  });

  // req: EF-UX-001
  it('titles a reader by its own label, not by the lower-case word the server gave it', () => {
    expect(targetLabel({ name: 'kavita', kind: 'kavita' })).toBe('Kavita');
    expect(targetLabel({ name: 'Kavita', kind: 'kavita' })).toBe('Kavita');
    expect(targetLabel({ name: 'Salon', kind: 'kavita' })).toBe('Salon'); // a name chosen stays
  });

  // req: EF-UX-001
  it('names what it knows and falls back to the raw word for the rest', () => {
    expect(readerName('native-folder')).toBe('Un simple dossier');
    expect(readerName('mystery')).toBe('mystery');
    expect(waitingLabel('auth_expired')).toBe('Connexion expirée');
    expect(waitingLabel('something_new')).toBe('À vérifier');
    expect(sourceName('gutenberg')).toBe('Project Gutenberg (libre de droits aux États-Unis)');
    expect(sourceName('acme-module')).toBe('acme-module');
    expect(stateTone('degraded')).toBe('danger');
    expect(stateTone('off')).toBe('neutral');
  });
});
