// Navigation by role (EF-UX-005). The server decides what a role is offered: `GET /api/v1/me`
// answers a list of destination ids (`nav`), and the screen only maps them to a label and a link.
// An id this client does not know is dropped; the screen never adds a destination of its own, so
// the admin tabs cannot appear for someone the server did not give them to (the routes behind them
// are refused to other roles by the server in any case).
import type { MessageKey } from '#lib/i18n/index.ts';
import type { IconName } from '#lib/ui/atoms/icons.ts';

export type NavId = 'home' | 'search' | 'requests' | 'approve' | 'activity' | 'settings';

export interface NavItem {
  id: NavId;
  href: string;
  labelKey: MessageKey;
}

const DESTINATIONS: Record<NavId, NavItem> = {
  home: { id: 'home', href: '/', labelKey: 'nav.home' },
  search: { id: 'search', href: '/chercher', labelKey: 'nav.search' },
  requests: { id: 'requests', href: '/mes-demandes', labelKey: 'nav.requests' },
  approve: { id: 'approve', href: '/a-approuver', labelKey: 'nav.approve' },
  activity: { id: 'activity', href: '/activite', labelKey: 'nav.activity' },
  settings: { id: 'settings', href: '/reglages', labelKey: 'nav.settings' }
};

/** M3-lite (plan, D1): the one setting that shrinks the family navigation to two tabs, Accueil and
 * Chercher. The admin tabs are not affected. */
export const FAMILY_NAV_LITE = false;
const LITE_HIDDEN: readonly NavId[] = ['requests'];

function isNavId(id: string): id is NavId {
  return Object.hasOwn(DESTINATIONS, id);
}

/** The tabs of `ids` (as answered by the server), in the server's order, without duplicates. */
export function navItems(ids: readonly string[], lite: boolean = FAMILY_NAV_LITE): NavItem[] {
  const seen = new Set<NavId>();
  const items: NavItem[] = [];
  for (const id of ids) {
    if (!isNavId(id) || seen.has(id) || (lite && LITE_HIDDEN.includes(id))) continue;
    seen.add(id);
    items.push(DESTINATIONS[id]);
  }
  return items;
}

// ---------------------------------------------------------------------------------------------
// The table of contents (docs/design/papier-et-encre.md, « Navigation »). The tabs above stay
// exactly the server's (EF-UX-005: a member gets three). Around them, the table of contents
// shelves every screen that has no other way in (the library, the saved selections, the
// collections, the offline copies, the modules, the passkeys, the trackers), each tied to
// something the server decided, never to a guess of the screen:
// - the places of one's own reading go to anyone signed in (the server gave tabs); the account
//   ones follow what the server allows: the trackers to an adult, the devices and the passkeys to
//   the administrator alone, nothing to a child (a parent sets those up);
// - the places of the administration hang under the `settings` tab, which the server gives to
//   the admin role alone (the routes behind them refuse every other role in any case).
export type Role = 'admin' | 'member' | 'child' | null;

export type PlaceId =
  | NavId
  | 'library'
  | 'selections'
  | 'collections'
  | 'offline'
  | 'marks'
  | 'profiles'
  | 'shelves'
  | 'setup'
  | 'health'
  | 'security'
  | 'advanced'
  | 'modules'
  | 'devices'
  | 'passkeys'
  | 'trackers'
  | 'import'
  | 'account';

export interface Place {
  id: PlaceId;
  href: string;
  labelKey: MessageKey;
  icon: IconName;
}

export interface PlaceGroup {
  id: 'read' | 'family' | 'instance' | 'account';
  labelKey: MessageKey;
  items: Place[];
}

const PLACES: Record<PlaceId, Place> = {
  home: { id: 'home', href: '/', labelKey: 'nav.home', icon: 'home' },
  library: { id: 'library', href: '/bibliotheque', labelKey: 'nav.library', icon: 'books' },
  selections: { id: 'selections', href: '/bibliotheque/selections', labelKey: 'nav.selections', icon: 'filter' },
  collections: { id: 'collections', href: '/collections', labelKey: 'nav.collections', icon: 'list' },
  search: { id: 'search', href: '/chercher', labelKey: 'nav.search', icon: 'search' },
  requests: { id: 'requests', href: '/mes-demandes', labelKey: 'nav.requests', icon: 'inbox' },
  marks: { id: 'marks', href: '/favoris', labelKey: 'nav.marks', icon: 'bookmark' },
  offline: { id: 'offline', href: '/hors-ligne', labelKey: 'nav.offline', icon: 'offline' },
  approve: { id: 'approve', href: '/a-approuver', labelKey: 'nav.approve', icon: 'stamp' },
  profiles: { id: 'profiles', href: '/reglages/profils', labelKey: 'nav.profiles', icon: 'users' },
  activity: { id: 'activity', href: '/activite', labelKey: 'nav.activity', icon: 'tasks' },
  setup: { id: 'setup', href: '/mise-en-route', labelKey: 'nav.setup', icon: 'toc' },
  health: { id: 'health', href: '/sante', labelKey: 'nav.health', icon: 'pulse' },
  shelves: { id: 'shelves', href: '/reglages/etageres', labelKey: 'nav.shelves', icon: 'books' },
  settings: { id: 'settings', href: '/reglages', labelKey: 'nav.settings', icon: 'gear' },
  security: { id: 'security', href: '/reglages/securite', labelKey: 'nav.security', icon: 'shield' },
  advanced: { id: 'advanced', href: '/reglages/avance', labelKey: 'nav.advanced', icon: 'gear' },
  modules: { id: 'modules', href: '/reglages/modules', labelKey: 'nav.modules', icon: 'plug' },
  devices: { id: 'devices', href: '/appareils', labelKey: 'nav.devices', icon: 'device' },
  passkeys: { id: 'passkeys', href: '/compte/passkeys', labelKey: 'nav.passkeys', icon: 'key' },
  trackers: { id: 'trackers', href: '/compte/trackers', labelKey: 'nav.trackers', icon: 'bookmark' },
  import: { id: 'import', href: '/import', labelKey: 'nav.import', icon: 'download' },
  account: { id: 'account', href: '/compte', labelKey: 'nav.account', icon: 'gear' }
};

/** The places whose name a child reads in other words. */
const CHILD_LABELS: Partial<Record<PlaceId, MessageKey>> = {
  marks: 'nav.marks_child',
  offline: 'nav.offline_child'
};

// The screens of the grown-ups (the administration, the household, the devices): a child who types
// their address is told, in her words, that the page is for the parents, and the screen is not
// drawn (it would only ask the server things it refuses her). The server refuses every route behind
// them to a child in any case (backend `test_child_surfaces.py`): this is the words, not the lock.
// The saved selections are the exception: the server does not refuse them to a child, but her
// screen is not hers to use (a grown-up's form), so she is told it is for the parents all the same.
// Under `/reglages`, her own two (the appearance, the notifications) stay hers, and so does the hub
// that leads to them.
const ADULT_SCREENS = [
  '/import',
  '/mise-en-route',
  '/sante',
  '/a-classer',
  '/a-ranger',
  '/bibliotheque/selections',
  '/a-approuver',
  '/corbeille',
  '/sources',
  '/appareils',
  '/activite/file',
  '/activite/historique',
  '/compte/passkeys',
  '/compte/sessions',
  '/reglages/'
] as const;
const CHILD_SETTINGS = ['/reglages/apparence', '/reglages/notifications'] as const;

const under = (pathname: string, prefix: string): boolean =>
  prefix.endsWith('/') ? pathname.startsWith(prefix) : pathname === prefix || pathname.startsWith(`${prefix}/`);

/** Whether `pathname` is a screen of the grown-ups that a child is told is not for her. */
export function barredForChild(pathname: string): boolean {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname;
  if (CHILD_SETTINGS.some((own) => under(path, own))) return false;
  return ADULT_SCREENS.some((prefix) => under(path, prefix));
}

/** The address of a place of the table of contents, for a screen that points to one. */
export const placeHref = (id: PlaceId): string => PLACES[id].href;

/** The role of `/api/v1/me`, as this client knows it; anything else is nobody. */
export function roleOf(value: unknown): Role {
  return value === 'admin' || value === 'member' || value === 'child' ? value : null;
}

/** The groups of the table of contents for the tabs `ids` the server answered and the role.
 * `setupRemaining` is the count of getting-started steps still to do: the administrator's entry
 * « Mise en route » is offered only while it is above zero. */
export function tableOfContents(
  ids: readonly string[],
  role: Role,
  lite: boolean = FAMILY_NAV_LITE,
  setupRemaining: number = 0
): PlaceGroup[] {
  const tabs = new Set(navItems(ids, lite).map((item) => item.id));
  if (tabs.size === 0) return []; // nobody signed in: no place at all
  const admin = tabs.has('settings');
  const child = role === 'child';
  // a child reads her places in her words (« Mes favoris », « Livres sans Internet »)
  const pick = (list: (PlaceId | false)[]): Place[] =>
    list
      .filter((id): id is PlaceId => id !== false)
      .map((id) => {
        const twin = CHILD_LABELS[id];
        return child && twin ? { ...PLACES[id], labelKey: twin } : PLACES[id];
      });
  const groups: PlaceGroup[] = [
    {
      id: 'read',
      labelKey: 'nav.group.read',
      items: pick([
        tabs.has('home') && 'home',
        'library',
        !child && 'selections',
        !child && 'collections',
        'marks',
        tabs.has('search') && 'search',
        tabs.has('requests') && 'requests',
        'offline'
      ])
    },
    { id: 'family', labelKey: 'nav.group.family', items: pick([tabs.has('approve') && 'approve', admin && 'profiles']) },
    {
      id: 'instance',
      labelKey: 'nav.group.instance',
      items: pick([
        admin && setupRemaining > 0 && 'setup', // only while steps remain
        // the places an administrator comes back to first: on a short screen the list scrolls, and
        // what sits at its end is never seen (Santé, Réglages and Import were under the fold)
        admin && 'health',
        // the shelves are what a source's series land on: a place of their own, not a sub-page
        // of the settings alone (L92)
        admin && 'shelves',
        admin && 'settings',
        admin && 'import',
        tabs.has('activity') && 'activity',
        admin && 'security',
        admin && 'advanced',
        admin && 'modules'
      ])
    },
    {
      id: 'account',
      labelKey: 'nav.group.account',
      // devices and passkeys are the administrator's to set up (the server refuses them to the other roles)
      items: pick([!child && 'account', admin && 'devices', admin && 'passkeys', !child && 'trackers'])
    }
  ];
  return groups.filter((group) => group.items.length > 0);
}

/** The tabs of the bar at the bottom of a phone: four places, the fifth button opens the table. */
export function tabBarPlaces(ids: readonly string[], role: Role, lite: boolean = FAMILY_NAV_LITE): Place[] {
  const all = tableOfContents(ids, role, lite).flatMap((group) => group.items);
  const has = (id: PlaceId) => all.some((place) => place.id === id);
  const order: PlaceId[] = ['home', 'library', 'search', has('approve') ? 'approve' : 'requests'];
  return order.filter(has).map((id) => PLACES[id]);
}

/** The place `pathname` belongs to: the longest href that is a prefix of it (`/` only itself). */
export function currentPlace(pathname: string, places: readonly Place[]): PlaceId | null {
  let best: Place | null = null;
  for (const place of places) {
    const inside = place.href === '/' ? pathname === '/' : pathname === place.href || pathname.startsWith(`${place.href}/`);
    if (inside && (!best || place.href.length > best.href.length)) best = place;
  }
  return best?.id ?? null;
}
