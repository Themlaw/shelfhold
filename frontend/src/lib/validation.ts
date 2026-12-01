// The words of the browser's own form validation (« Please fill out this field. ») follow the
// language of the browser, not the one of the interface. A bubble that says something else than the
// page is read as a fault: the interface gives the sentence itself, in its language.
import { t } from '#lib/i18n/index.ts';

type Control = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement;

const isControl = (node: EventTarget | null): node is Control =>
  node instanceof HTMLInputElement || node instanceof HTMLSelectElement || node instanceof HTMLTextAreaElement;

/** The sentence for what the browser found wrong with a control, or `null` for what it says well enough. */
export function validationMessage(control: Control): string | null {
  const { validity } = control;
  if (validity.valueMissing) return control.type === 'checkbox' ? t('ui.validation.check') : t('ui.validation.required');
  if (validity.typeMismatch || validity.badInput) return t('ui.validation.format');
  return null;
}

/** Puts the sentences of the interface in the bubbles of every form of the document. Returns what removes them. */
export function translateValidation(root: Document = document): () => void {
  const onInvalid = (event: Event) => {
    const control = event.target;
    if (!isControl(control)) return;
    const message = validationMessage(control);
    if (message) control.setCustomValidity(message);
  };
  // a sentence set here is lifted as soon as the person types or chooses, or the field could never be valid again
  const onEdit = (event: Event) => {
    if (isControl(event.target)) event.target.setCustomValidity('');
  };
  root.addEventListener('invalid', onInvalid, true);
  root.addEventListener('input', onEdit, true);
  root.addEventListener('change', onEdit, true);
  return () => {
    root.removeEventListener('invalid', onInvalid, true);
    root.removeEventListener('input', onEdit, true);
    root.removeEventListener('change', onEdit, true);
  };
}
