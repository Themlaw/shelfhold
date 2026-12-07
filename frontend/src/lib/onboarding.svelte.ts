// The onboarding as one continuous journey (EF-UX-001): the account, then everything the instance
// needs, each in its turn on the same page — the sources, the reader, the shared folder, the
// shelves, the keyring and the country. This file holds what the steps share: their order, the
// way a step is named in the getting-started list and in the address, and the guarded action that
// asks a stale password in place. Nothing here decides for the server.
import type { StepId, StepState } from '#lib/gettingStarted.ts';
import type { ProblemView } from '#lib/problems.ts';
import { attempt } from '#lib/wizard.ts';

export type OnbStep = 'account' | 'sources' | 'reader' | 'folder' | 'shelves' | 'keyring' | 'country';

/** The steps of the journey, in the order they are asked. The account is asked only on a new
 * instance, and the shared folder only when a reader holds one (a Kavita connected before). */
export function journeyOf(opts: { account: boolean; folder: boolean }): OnbStep[] {
  const steps: OnbStep[] = [];
  if (opts.account) steps.push('account');
  steps.push('sources', 'reader');
  if (opts.folder) steps.push('folder');
  steps.push('shelves', 'keyring', 'country');
  return steps;
}

/** The step of the getting-started list a step of the journey settles (the folder has none: it is
 * part of the reader). */
export const SERVER_STEP: Readonly<Partial<Record<OnbStep, StepId>>> = {
  sources: 'sources',
  reader: 'readers',
  shelves: 'shelves',
  keyring: 'keyring',
  country: 'jurisdiction'
};

/** The steps the address can ask for (`?step=`): the ones of the getting-started list that the
 * journey carries. Anything else is no step. */
export function stepOfQuery(value: string | null): OnbStep | null {
  const found = (Object.entries(SERVER_STEP) as [OnbStep, StepId][]).find(([, id]) => id === value);
  return found ? found[0] : null;
}

/** The first step of the journey the instance still has to settle: not done, not answered, not
 * set aside. The account and the folder are not in the list: they are asked when the journey
 * reaches them. */
export function firstToDo(order: readonly OnbStep[], states: Partial<Record<StepId, StepState>>): OnbStep | null {
  for (const step of order) {
    const id = SERVER_STEP[step];
    if (id === undefined) continue;
    if (states[id] === 'todo') return step;
  }
  return null;
}

/** An action of the journey that asks for a fresh password in place when the server wants one,
 * and says a lost session or a refusal instead of going on. */
export class Guarded {
  busy = $state(false);
  problem = $state<ProblemView | null>(null);
  reauthMethods = $state<string[] | null>(null);
  signedOut = $state(false);
  #retry: (() => Promise<boolean>) | null = null;

  async run(action: () => Promise<void>): Promise<boolean> {
    this.busy = true;
    this.problem = null;
    this.#retry = () => this.run(action);
    try {
      return await attempt(action, {
        reauth: (methods) => (this.reauthMethods = methods),
        signedOut: () => (this.signedOut = true),
        problem: (view) => (this.problem = view)
      });
    } finally {
      this.busy = false;
    }
  }

  async afterReauth(): Promise<void> {
    const again = this.#retry;
    this.reauthMethods = null;
    if (again) await again();
  }

  cancelReauth(): void {
    this.#retry = null;
    this.reauthMethods = null;
  }
}
