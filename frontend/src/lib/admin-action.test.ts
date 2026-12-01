import { describe, expect, it, vi } from 'vitest';
import { AdminAction } from './admin-action.svelte.ts';

const stale = { status: 401, code: 'reauth_required', reauth_methods: ['password'] };

describe('AdminAction', () => {
  // req: EF-USR-022
  it('runs what follows a success also when the password had to be asked again first', async () => {
    const action = new AdminAction();
    const save = vi.fn().mockRejectedValueOnce(stale).mockResolvedValueOnce(undefined);
    const then = vi.fn();
    expect(await action.act(save, undefined, then)).toBe(false); // the prompt is shown, nothing is said yet
    expect(action.reauthMethods).toEqual(['password']);
    expect(then).not.toHaveBeenCalled();
    await action.afterReauth();
    expect(save).toHaveBeenCalledTimes(2);
    expect(then).toHaveBeenCalledTimes(1);
  });

  // req: EF-USR-022
  it('does not run it when the server refuses', async () => {
    const action = new AdminAction();
    const then = vi.fn();
    expect(await action.act(() => Promise.reject({ status: 403, code: 'forbidden' }), undefined, then)).toBe(false);
    expect(then).not.toHaveBeenCalled();
  });
});
