// Pure SPA served by the backend (ADR-0013): no server rendering, no prerendering.
import { redirect } from '@sveltejs/kit';
import { rememberAppearance, sanitize, type Appearance } from '#lib/themes/index.ts';
import { detectLanguage, setUiLanguage, type Language } from '#lib/i18n/index.ts';
import { roleOf } from '#lib/nav.ts';
import { SIGN_IN_PAGE, signInHref } from '#lib/session.ts';

export const ssr = false;
export const prerender = false;

type Fetch = typeof fetch;
const WIZARD_ACCOUNT = '/assistant/compte';

/** Addresses a visitor guesses: `/connexion` is the sign-in page of the server (a full load), `/recherche`
 * the search screen. */
const SIGN_IN_ALIAS = '/connexion';
const SEARCH_ALIAS = '/recherche';

async function read(fetcher: Fetch, path: string): Promise<Record<string, unknown> | null> {
  try {
    const response = await fetcher(path);
    return response.ok ? ((await response.json()) as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

/** `/api/v1/me`, with whether the server refused the session (401 or 403) and whether nobody is signed in
 * (401): a network failure is neither. */
async function readMe(
  fetcher: Fetch
): Promise<{ me: Record<string, unknown> | null; refused: boolean; anonymous: boolean }> {
  try {
    const response = await fetcher('/api/v1/me');
    const anonymous = response.status === 401;
    const refused = anonymous || response.status === 403;
    return { me: response.ok ? ((await response.json()) as Record<string, unknown>) : null, refused, anonymous };
  } catch {
    return { me: null, refused: false, anonymous: false };
  }
}

/** The language of the interface (ENF-I18N-001): the preference of the profile, else the language
 * of the instance (the public status, read before sign-in), else the browser's. */
function language(
  preferences: Record<string, unknown> | null,
  instance: Record<string, unknown> | null,
  browserLanguages?: readonly string[]
): Language {
  const chosen = preferences?.language;
  if (chosen === 'fr' || chosen === 'en') return chosen;
  const served = instance?.language;
  if (served === 'fr' || served === 'en') return served;
  // Neither a preference nor a readable status: the browser languages decide (ENF-I18N-001)
  return detectLanguage(browserLanguages);
}

/** What every screen needs: the address of the source (offered to anyone, ENF-LEG-012) and, for
 * someone who is signed in, the appearance chosen on the server (EF-UX-012) and the navigation of their role (EF-UX-005). A failure of either
 * never fails the screen. */
export async function load({
  fetch: fetcher,
  url,
  untrack,
  navigate = (href: string) => location.replace(href)
}: {
  fetch: Fetch;
  url?: URL;
  untrack?: <T>(fn: () => T) => T;
  /** a full load of a page of the server (the sign-in page is not a screen of this application) */
  navigate?: (href: string) => void;
}) {
  const [source, meRead] = await Promise.all([read(fetcher, '/api/v1/source'), readMe(fetcher)]);
  const me = meRead.me;
  // The preferences are the signed-in person's: asked of nobody, they would only answer 401 (the
  // sign-in page and the first account screen load this layout too).
  const preferences = me === null ? null : await read(fetcher, '/api/v1/me/preferences');
  // The language of the instance (ENF-I18N-001): the status is public, so it is read before
  // sign-in; the preference of a signed-in person wins over it, and the status is read for them
  // only when their preference is not one the catalogs speak.
  const preference = preferences?.language;
  const speaksPreference = preference === 'fr' || preference === 'en';
  const setup =
    me === null || !speaksPreference ? await read(fetcher, '/api/v1/setup/status') : null;
  // A new instance has no account: whatever the address opened, the first-run wizard starts on
  // the account screen (EF-UX-001). Nothing to type: opening `/` is the whole way in. Only
  // someone nobody knows can be on a new instance, so the status is read for them alone, and the
  // address is read untracked: the screen does not run its reads again at each navigation.
  let needsAdmin = false;
  if (me === null) {
    const path = untrack && url ? untrack(() => url.pathname) : (url?.pathname ?? '/');
    needsAdmin = setup?.needs_admin === true;
    if (needsAdmin && path !== WIZARD_ACCOUNT && !path.startsWith('/assistant/')) {
      redirect(307, WIZARD_ACCOUNT);
    }
  }
  // The guessed address of the search screen leads to it, signed in or not (a visitor is then sent to the
  // sign-in page like for any screen).
  const path = untrack && url ? untrack(() => url.pathname) : (url?.pathname ?? '/');
  const search = untrack && url ? untrack(() => url.search) : (url?.search ?? '');
  if (path === SEARCH_ALIAS) redirect(307, `/chercher${search}`);
  // Nobody signed in (the server answered 401) on an instance that has its admin: a visitor sees nothing
  // of the house, not even its name. Every address leads to the plain sign-in page, asking to come back to
  // what was opened (the check of `next` is the server's). A network failure is not that: an offline
  // shell still opens.
  let signedOut = false;
  if (url && me === null && meRead.anonymous && !needsAdmin) {
    signedOut = true;
    navigate(path === SIGN_IN_ALIAS || (path === '/' && !search) ? SIGN_IN_PAGE : signInHref(`${path}${search}`));
  }
  const sourceUrl = typeof source?.source_url === 'string' ? source.source_url : null;
  let appearance: Appearance | null = null;
  if (preferences) {
    appearance = sanitize({ theme: preferences.theme, colorScheme: preferences.color_scheme });
    if (typeof localStorage !== 'undefined') rememberAppearance(localStorage, appearance);
  }
  // The tabs the server offers to the signed-in role (EF-UX-005); nobody signed in: none.
  const nav = Array.isArray(me?.nav) ? me.nav.filter((id): id is string => typeof id === 'string') : [];
  const profileId = typeof me?.id === 'string' ? me.id : null; // the owner of the offline copies on this browser (L16b)
  // who is signed in, for the masthead and the place of each entry of the table of contents
  const role = roleOf(me?.role);
  // The administrator's list of getting-started steps still to do: « Mise en route » stays in the
  // table of contents while it is above zero. Read for the administrator alone; a failure is no
  // reason to fail the screen (the entry is then simply not offered).
  let setupRemaining = 0;
  if (role === 'admin') {
    const steps = await read(fetcher, '/api/v1/setup/steps');
    setupRemaining = typeof steps?.remaining === 'number' ? steps.remaining : 0;
  }
  const user = role && typeof me?.username === 'string' ? { name: me.username, role } : null;
  // Detect language before any render (ENF-I18N-001): profile preference first, then the language
  // of the instance, then the browser languages.
  // navigator.languages is only available in the browser; in a pure SPA (ssr=false) this is always the case.
  const browserLangs = typeof navigator !== 'undefined' ? navigator.languages : undefined;
  // set here, before the layout renders: the first screen speaks one language (ENF-I18N-001)
  const uiLanguage = language(preferences, setup, browserLangs);
  setUiLanguage(uiLanguage);
  return {
    sourceUrl,
    appearance,
    nav,
    language: uiLanguage,
    profileId,
    user,
    canChangePassword: me?.can_change_password === true,
    sessionLost: meRead.refused,
    signedOut,
    needsAdmin,
    setupRemaining
  };
}
