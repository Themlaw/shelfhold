// The first sight of the page: a masthead and « the library is opening », drawn by the client
// hook before the shell has its answers (about the session, the preferences, the source), and
// taken away by the first screen that is drawn.
import { mount, unmount } from 'svelte';
import BootScreen from '#lib/ui/organisms/BootScreen.svelte';

const ID = 'boot-screen';
let shown: ReturnType<typeof mount> | null = null;

export function showBoot(): void {
  if (typeof document === 'undefined' || document.getElementById(ID)) return;
  const host = document.createElement('div');
  host.id = ID;
  document.body.append(host);
  shown = mount(BootScreen, { target: host });
}

export function hideBoot(): void {
  if (typeof document === 'undefined') return;
  if (shown) void unmount(shown);
  shown = null;
  document.getElementById(ID)?.remove();
}
