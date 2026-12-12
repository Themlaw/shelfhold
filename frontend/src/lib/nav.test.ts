import { describe, expect, it } from 'vitest';
import { navItems, tableOfContents } from './nav';

const FAMILY = ['home', 'search', 'requests'];
const ids = (list: { id: string }[]) => list.map((i) => i.id);

describe('navigation by role (EF-UX-005)', () => {
  // req: EF-UX-005
  it('test_nav_by_role: the tabs are the ids the server answered, in its order', () => {
    expect(ids(navItems(FAMILY))).toEqual(FAMILY);
    expect(ids(navItems([...FAMILY, 'approve', 'activity', 'settings']))).toEqual([
      ...FAMILY,
      'approve',
      'activity',
      'settings'
    ]);
  });

  // req: EF-UX-005
  it('offers nothing of its own: no ids from the server, no tabs', () => {
    expect(navItems([])).toEqual([]);
  });

  // req: EF-UX-005
  it('drops an unknown id, a duplicate and anything that is not a destination of this client', () => {
    expect(ids(navItems(['home', 'home', 'admin', '__proto__', 'constructor', 'toString']))).toEqual([
      'home'
    ]);
  });

  // req: EF-UX-005
  it('M3-lite: one setting shrinks the family navigation to Accueil and Chercher', () => {
    expect(ids(navItems(FAMILY, true))).toEqual(['home', 'search']);
    expect(ids(navItems([...FAMILY, 'activity', 'settings'], true))).toEqual([
      'home',
      'search',
      'activity',
      'settings'
    ]);
  });
});

describe('« Mise en route » in the table of contents', () => {
  const ADMIN = ['home', 'search', 'requests', 'approve', 'activity', 'settings'];
  const places = (setupRemaining: number, role: 'admin' | 'member' = 'admin', tabs = ADMIN) =>
    tableOfContents(tabs, role, false, setupRemaining)
      .flatMap((group) => group.items)
      .map((place) => place.id);

  // req: EF-UX-001
  it('is offered to the administrator while steps remain, in the group of the instance', () => {
    expect(places(4)).toContain('setup');
    const group = tableOfContents(ADMIN, 'admin', false, 4).find((g) => g.id === 'instance');
    expect(group?.items[0]).toMatchObject({ id: 'setup', href: '/mise-en-route' });
  });

  // req: EF-UX-001
  it('goes away when no step is left', () => {
    expect(places(0)).not.toContain('setup');
    expect(tableOfContents(ADMIN, 'admin').flatMap((g) => g.items.map((p) => p.id))).not.toContain('setup');
  });

  // req: EF-UX-001, EF-UX-005
  it('is never offered to a role the server gave no settings tab', () => {
    expect(places(4, 'member', FAMILY)).not.toContain('setup');
  });
});

describe('les étagères dans la navigation (L92)', () => {
  const ADMIN = ['home', 'search', 'requests', 'approve', 'activity', 'settings'];
  const places = (tabs = ADMIN, role: 'admin' | 'member' | 'child' = 'admin') =>
    tableOfContents(tabs, role, false, 0).flatMap((group) => group.items);

  // req: EF-UX-001, EF-EXP-002
  it('are found from the table of contents, not only under Réglages › Étagères', () => {
    expect(places()).toContainEqual(
      expect.objectContaining({ id: 'shelves', href: '/reglages/etageres' })
    );
  });

  // req: EF-USR-024
  it('are offered to the administrator alone: a child has no door to them', () => {
    // the server gives the settings tab to the administrator; without it, no place of the
    // administration is in the table at all
    expect(places(FAMILY, 'child').map((place) => place.id)).not.toContain('shelves');
    expect(places(FAMILY, 'member').map((place) => place.id)).not.toContain('shelves');
  });
});
