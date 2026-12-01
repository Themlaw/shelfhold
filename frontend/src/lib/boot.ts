// The first sight of the page: a masthead and « the library is opening », drawn by the client
// hook before the shell has its answers (about the session, the preferences, the source), and
// taken away by the first screen that is drawn.
import { mount, unmount } from 'svelte';
import BootScreen from '#lib/ui/organisms/BootScreen.svelte';

const ID = 'boot-screen';
const STATIC_ID = 'boot-static'; // drawn by src/app.html before any script ran
let shown: ReturnType<typeof mount> | null = null;

export function showBoot(): void {
  if (typeof document === 'undefined') return;
  document.getElementById(STATIC_ID)?.remove(); // the page now says it in its own words
  if (document.getElementById(ID)) return;
  const host = document.createElement('div');
  host.id = ID;
  document.body.append(host);
  shown = mount(BootScreen, { target: host });
}

export function hideBoot(): void {
  if (typeof document === 'undefined') return;
  if (shown) void unmount(shown);
  shown = null;
  document.getElementById(STATIC_ID)?.remove();
  document.getElementById(ID)?.remove();
}

const ICON_ID = 'app-icon';

/** The icon of the tab, once a session is confirmed (`/me` answered 200): before that, a visitor who
 * is not signed in sees no logo, here as on the sign-in page of the server (ENF-PRIV-002). */
export function showAppIcon(): void {
  if (typeof document === 'undefined' || document.getElementById(ICON_ID)) return;
  const link = document.createElement('link');
  link.id = ICON_ID;
  link.rel = 'icon';
  link.type = 'image/svg+xml';
  link.href = '/icons/icon.svg';
  document.head.append(link);
}
