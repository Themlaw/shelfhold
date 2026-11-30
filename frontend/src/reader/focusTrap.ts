// A sheet of the reader (settings, help) is a dialog: the focus goes in when it opens, Tab and
// Shift+Tab go round inside it (never out to the buttons that the sheet hides), and what gives the
// focus back is the screen's (it knows the button that opened the sheet).
const FOCUSABLE =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function focusTrap(node: HTMLElement): { destroy(): void } {
  // a group of radios is one stop of the Tab order: its checked one (or its first, when none is)
  const stop = (el: HTMLElement): boolean => {
    if (el.hidden) return false;
    if (!(el instanceof HTMLInputElement) || el.type !== 'radio' || el.name === '') return true;
    const group = [...node.querySelectorAll<HTMLInputElement>(`input[type="radio"]`)].filter((r) => r.name === el.name);
    const chosen = group.find((r) => r.checked);
    return (chosen ?? group[0]) === el;
  };
  const items = (): HTMLElement[] => [...node.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(stop);

  const onKeydown = (event: KeyboardEvent): void => {
    if (event.key !== 'Tab' || event.altKey || event.ctrlKey || event.metaKey) return;
    const list = items();
    const first = list[0];
    const last = list[list.length - 1];
    if (!first || !last) {
      event.preventDefault();
      return;
    }
    const active = document.activeElement;
    const inside = active !== null && node.contains(active);
    if (event.shiftKey && (!inside || active === first)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && (!inside || active === last)) {
      event.preventDefault();
      first.focus();
    }
  };

  document.addEventListener('keydown', onKeydown, true);
  queueMicrotask(() => items()[0]?.focus()); // in: the first control of the sheet
  return { destroy: () => document.removeEventListener('keydown', onKeydown, true) };
}
