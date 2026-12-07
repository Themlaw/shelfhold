// The getting-started checklist as the screens read it. The server says, step by step, whether
// the instance already holds it (`done`), whether the administrator set it aside (`later`) or
// answered that they read in Shelfhold (`chosen`); this file only adds the words and the place
// each step leads to. Only the account is required: every other step can wait.
import type { GettingStartedOut } from '#lib/api/types.gen.ts';
import { t, type MessageKey } from '#lib/i18n/index.ts';
import type { IconName } from '#lib/ui/atoms/icons.ts';
import type { SummaryStep } from '#lib/ui/organisms/JourneySummary.svelte';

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

/** The steps the onboarding carries, which the list takes up again there: « Reprendre » for one
 * set aside or not yet done, « Modifier » for one that is settled. The list itself configures
 * nothing. */
const IN_ONBOARDING: readonly StepId[] = ['sources', 'readers', 'shelves', 'keyring', 'jurisdiction'];
export const inOnboarding = (id: StepId): boolean => IN_ONBOARDING.includes(id);
export function resumeHref(id: StepId): string {
  return `/assistant/compte?step=${id}`;
}

export const STEPS: readonly StepMeta[] = [
  { id: 'account', href: null, icon: 'user', titleKey: 'setup.step.account.title', whyKey: 'setup.step.account.why', buttonKey: null },
  {
    id: 'sources',
    href: resumeHref('sources'),
    icon: 'antenna',
    titleKey: 'setup.step.sources.title',
    whyKey: 'setup.step.sources.why',
    askKey: 'setup.step.sources.ask',
    buttonKey: 'setup.step.sources.button'
  },
  {
    id: 'readers',
    href: resumeHref('readers'),
    icon: 'send',
    titleKey: 'setup.step.readers.title',
    askKey: 'setup.step.readers.ask',
    whyKey: 'setup.step.readers.why',
    buttonKey: 'setup.step.readers.button',
    chooseKey: 'setup.step.readers.choose'
  },
  {
    id: 'shelves',
    href: resumeHref('shelves'),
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
    href: resumeHref('keyring'),
    icon: 'key',
    titleKey: 'setup.step.keyring.title',
    whyKey: 'setup.step.keyring.why',
    askKey: 'setup.step.keyring.ask',
    buttonKey: 'setup.step.keyring.button'
  },
  {
    id: 'jurisdiction',
    href: resumeHref('jurisdiction'),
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
    if (!found) continue;
    // a reader already connected is managed where the readers are listed: the onboarding would
    // offer to connect a second one
    const href = meta.id === 'readers' && found.state === 'done' ? '/reglages/destinations' : meta.href;
    views.push({ ...meta, href, state: found.state, count: found.count ?? null });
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

/** The word of a state as the summary tells it. */
function stateLabelKey(state: SummaryStep['state']): MessageKey {
  return state === 'current'
    ? 'setup.state.current'
    : state === 'chosen'
      ? 'setup.state.chosen'
      : state === 'later'
        ? 'setup.state.later'
        : state === 'done'
          ? 'setup.state.done'
          : 'setup.state.todo';
}

/** The steps as the « Sommaire » of the journey tells them: the title, the state and its word,
 * one row per step, `current` for the one in hand. Shared by the getting-started page and the
 * screens the journey leads to (the reader, the adoption), so the frame says the same thing
 * wherever the person stands. */
export function journeySteps(answer: GettingStartedOut, current: StepId | null): SummaryStep[] {
  return stepViews(answer).map((step) => {
    const state: SummaryStep['state'] = step.id === current ? 'current' : step.state;
    return {
      id: step.id,
      title: t(step.titleKey),
      state,
      stateLabel: t(stateLabelKey(state)),
      href: step.href
    };
  });
}

/** « 8 réglées sur 9, 1 remise à plus tard »: a step set aside is never counted as done. */
export function journeyCount(steps: SummaryStep[]): string {
  const settled = steps.filter((step) => step.state === 'done' || step.state === 'chosen').length;
  const later = steps.filter((step) => step.state === 'later').length;
  const count = t('setup.summary.count', { done: settled, total: steps.length });
  return later > 0 ? `${count}, ${t('setup.summary.later', { count: later })}` : count;
}
