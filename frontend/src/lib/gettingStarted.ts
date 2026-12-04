// The getting-started checklist as the screens read it. The server says, step by step, whether
// the instance already holds it (`done`), whether the administrator set it aside (`later`) or
// answered that they read in Shelfhold (`chosen`); this file only adds the words and the place
// each step leads to. Only the account is required: every other step can wait.
import type { GettingStartedOut } from '#lib/api/types.gen.ts';
import type { MessageKey } from '#lib/i18n/index.ts';
import type { IconName } from '#lib/ui/atoms/icons.ts';

export type StepId = GettingStartedOut['steps'][number]['id'];
export type StepState = GettingStartedOut['steps'][number]['state'];

export interface StepMeta {
  id: StepId;
  href: string | null; // null: the step is made on the page itself
  icon: IconName;
  titleKey: MessageKey;
  /** the step asked as a question, on the card of the next step */
  askKey?: MessageKey;
  whyKey: MessageKey;
  buttonKey: MessageKey | null;
  /** a step that can be answered without doing it ("I read in Shelfhold") */
  chooseKey?: MessageKey;
}

export const STEPS: readonly StepMeta[] = [
  { id: 'account', href: null, icon: 'user', titleKey: 'setup.step.account.title', whyKey: 'setup.step.account.why', buttonKey: null },
  {
    id: 'sources',
    href: '/sources/ajouter',
    icon: 'antenna',
    titleKey: 'setup.step.sources.title',
    whyKey: 'setup.step.sources.why',
    askKey: 'setup.step.sources.ask',
    buttonKey: 'setup.step.sources.button'
  },
  {
    id: 'readers',
    href: '/reglages/destinations/ajouter',
    icon: 'send',
    titleKey: 'setup.step.readers.title',
    askKey: 'setup.step.readers.ask',
    whyKey: 'setup.step.readers.why',
    buttonKey: 'setup.step.readers.button',
    chooseKey: 'setup.step.readers.choose'
  },
  {
    id: 'shelves',
    href: '/reglages/etageres',
    icon: 'books',
    titleKey: 'setup.step.shelves.title',
    whyKey: 'setup.step.shelves.why',
    askKey: 'setup.step.shelves.ask',
    buttonKey: 'setup.step.shelves.button'
  },
  {
    id: 'devices',
    href: '/appareils',
    icon: 'device',
    titleKey: 'setup.step.devices.title',
    whyKey: 'setup.step.devices.why',
    askKey: 'setup.step.devices.ask',
    buttonKey: 'setup.step.devices.button'
  },
  {
    id: 'profiles',
    href: '/reglages/profils',
    icon: 'users',
    titleKey: 'setup.step.profiles.title',
    whyKey: 'setup.step.profiles.why',
    askKey: 'setup.step.profiles.ask',
    buttonKey: 'setup.step.profiles.button'
  },
  {
    id: 'backup',
    href: '/reglages/securite',
    icon: 'drive',
    titleKey: 'setup.step.backup.title',
    whyKey: 'setup.step.backup.why',
    askKey: 'setup.step.backup.ask',
    buttonKey: 'setup.step.backup.button'
  },
  {
    id: 'keyring',
    href: '/reglages/securite',
    icon: 'key',
    titleKey: 'setup.step.keyring.title',
    whyKey: 'setup.step.keyring.why',
    askKey: 'setup.step.keyring.ask',
    buttonKey: 'setup.step.keyring.button'
  },
  {
    id: 'jurisdiction',
    href: '/reglages/securite',
    icon: 'stamp',
    titleKey: 'setup.step.jurisdiction.title',
    whyKey: 'setup.step.jurisdiction.why',
    askKey: 'setup.step.jurisdiction.ask',
    buttonKey: 'setup.step.jurisdiction.button'
  }
];

export interface StepView extends StepMeta {
  state: StepState;
  count: number | null;
}

/** The steps of the answer, in the order of the page; one the server did not name is dropped, one
 * this client does not know is dropped too (never shown half-way). */
export function stepViews(answer: GettingStartedOut): StepView[] {
  const views: StepView[] = [];
  for (const meta of STEPS) {
    const found = answer.steps.find((s) => s.id === meta.id);
    if (found) views.push({ ...meta, state: found.state, count: found.count ?? null });
  }
  return views;
}

/** How many steps still wait for a decision (not done, not set aside). */
export function stepsRemaining(answer: GettingStartedOut): number {
  return answer.remaining;
}

/** The step is settled: the instance holds it, or the administrator answered. `later` is not
 * settled, only set aside. */
export function isSettled(state: StepState): boolean {
  return state === 'done' || state === 'chosen';
}
