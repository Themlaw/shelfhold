import { afterEach, describe, expect, it } from 'vitest';
import { translateValidation } from './validation.ts';

let stop = () => {};
afterEach(() => {
  stop();
  document.body.replaceChildren();
});

describe('the bubble of a form that is not filled', () => {
  // req: ENF-I18N-001
  it('says it in the language of the interface, and lets go when the person types', () => {
    stop = translateValidation();
    document.body.innerHTML = '<form><input id="n" required><input id="e" type="email"></form>';
    const form = document.querySelector('form')!;
    const name = document.getElementById('n') as HTMLInputElement;
    expect(form.reportValidity()).toBe(false);
    expect(name.validationMessage).toBe('Renseignez ce champ.');
    name.value = 'x';
    name.dispatchEvent(new Event('input', { bubbles: true }));
    expect(name.validationMessage).toBe('');
    const email = document.getElementById('e') as HTMLInputElement;
    email.value = 'nope';
    expect(form.reportValidity()).toBe(false);
    expect(email.validationMessage).toBe('Cette valeur n’a pas le bon format.');
  });
});
