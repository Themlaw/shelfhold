// Where the focus goes when a screen changes (WCAG 2.4.3, the usual way of an accessible single-page
// app): the title of the new page, so that a keyboard or a screen reader starts from what the page
// is about, never from the top of the document.

/** Gives the focus to `target` (which takes a `tabindex` of -1 if it had none). With `outline`, it
 * carries `data-landed` until the focus leaves it: the style outlines it, as a focus set by a script
 * is not always reported as a visible one. */
export function land(target: HTMLElement, outline = false): void {
  if (!target.hasAttribute('tabindex')) target.setAttribute('tabindex', '-1');
  if (outline) {
    target.dataset.landed = 'true';
    target.addEventListener('blur', () => delete target.dataset.landed, { once: true });
  }
  target.focus();
}

/** The title the focus goes to in `root`, else `root` itself. */
export const titleOf = (root: HTMLElement): HTMLElement => root.querySelector<HTMLElement>('h1') ?? root;

/** After a navigation: the focus goes to the first title of `root`; a page that draws its title once
 * its data came is waited for (a short while), then `root` takes the focus. Returns what stops the wait. */
export function landOnTitle(root: HTMLElement, wait = 1500): () => void {
  const found = root.querySelector<HTMLElement>('h1');
  if (found) {
    land(found);
    return () => {};
  }
  const observer = new MutationObserver(() => {
    const title = root.querySelector<HTMLElement>('h1');
    if (!title) return;
    stop();
    land(title);
  });
  const timer = setTimeout(() => {
    stop();
    land(root);
  }, wait);
  function stop(): void {
    observer.disconnect();
    clearTimeout(timer);
  }
  observer.observe(root, { childList: true, subtree: true });
  return stop;
}
