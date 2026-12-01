// What an admin screen does with the answer to one action: the server's own words when it
// refuses, a short confirmation when it agrees, and a stale password asked again in place and the
// action run once more (EF-USR-022). Shared by the screens of the library and of the accounts.
import { Reauth } from '#lib/guard.svelte.ts';
import { problemView, type ProblemView } from '#lib/problems.ts';

export class AdminAction extends Reauth {
  problem = $state<ProblemView | null>(null);
  notice = $state<string | null>(null);
  busy = $state(false);

  /** Run `action`; true when the server agreed. A refusal is kept in `problem`, never thrown.
   * `then` runs once the server agreed, also when it agreed only after the password was asked
   * again in place (the caller's own confirmation and refresh must not be lost to the prompt). */
  async act(action: () => Promise<void>, done?: string, then?: () => void | Promise<void>): Promise<boolean> {
    this.problem = null;
    this.notice = null;
    this.busy = true;
    try {
      await action();
      if (done) this.notice = done;
    } catch (error) {
      if (this.askAgain(error, async () => void (await this.act(action, done, then)))) return false;
      this.problem = problemView(error);
      return false;
    } finally {
      this.busy = false;
    }
    await then?.();
    return true;
  }

  clear(): void {
    this.problem = null;
    this.notice = null;
  }
}
