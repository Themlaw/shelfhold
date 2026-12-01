// When the offline sync runs (M5 L16b): at start, when the network comes back, after the delay a
// busy server asked for; and sign-out leaves nothing (EF-LEC-012, EF-LEC-007).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { KeepApi } from './keep.ts';
import { createOfflineStore, type OfflineStore } from './store.ts';
import { memoryEnv, type MemoryEnv } from './testing.ts';

const held = vi.hoisted(() => ({ env: null as unknown as MemoryEnv }));
vi.mock('./idb.ts', () => ({ idbEnv: () => held.env }));

const { adoptSignedInProfile, guardOfflineSession, offlineStore, onOfflineChanged, startOfflineSync, wipeOfflineCopies } = await import('./runtime.ts');
const ALICE = '01JALICE00000000000000000A';

const api = (over: Partial<KeepApi> = {}): KeepApi => ({
  works: vi.fn(async () => ({ status: 200, since: 'tok', removed: [] })),
  publication: vi.fn(async () => ({ status: 404 })),
  putPosition: vi.fn(async () => ({ status: 200 })),
  entry: vi.fn(async () => new Response('x')),
  ...over
});

held.env = memoryEnv(); // the module keeps its store: one environment for the file, wiped between tests
beforeEach(async () => {
  await createOfflineStore(held.env).wipeAll();
  vi.useFakeTimers();
});
afterEach(() => vi.useRealTimers());

describe('startOfflineSync', () => {
  // req: EF-LEC-007
  it('activates the profile, sends the queue, and comes back after Retry-After when the server is busy', async () => {
    const store: OfflineStore = offlineStore();
    const target = new EventTarget();
    const put = vi.fn().mockResolvedValueOnce({ status: 503, retryAfter: 5 }).mockResolvedValue({ status: 200 });
    const stop = startOfflineSync(ALICE, { api: api({ putPosition: put }), target: target as never });
    await vi.waitFor(async () => expect(await store.activeProfile()).toBe(ALICE));
    await store.queuePosition(ALICE, { carrier_type: 'content', carrier_id: 'C1', client_ts: '2026-11-19T09:00:00Z', locator: { v: 1 } });
    target.dispatchEvent(new Event('online'));
    await vi.waitFor(() => expect(put).toHaveBeenCalledTimes(1));
    expect(await store.queued(ALICE)).toHaveLength(1); // kept
    await vi.advanceTimersByTimeAsync(5000);
    await vi.waitFor(() => expect(put).toHaveBeenCalledTimes(2));
    expect(await store.queued(ALICE)).toEqual([]);
    stop();
  });

  // req: EF-LEC-012
  it('stops listening and waiting once stopped', async () => {
    const target = new EventTarget();
    const works = vi.fn(async () => ({ status: 200, since: 'tok', removed: [] }));
    const stop = startOfflineSync(ALICE, { api: api({ works }), target: target as never });
    await vi.waitFor(() => expect(works).toHaveBeenCalled());
    stop();
    const calls = works.mock.calls.length;
    target.dispatchEvent(new Event('online'));
    await vi.advanceTimersByTimeAsync(60_000);
    expect(works.mock.calls.length).toBe(calls);
  });
});

describe('wipeOfflineCopies', () => {
  // req: EF-LEC-012
  it('wipes every copy and never throws', async () => {
    const store = createOfflineStore(held.env);
    await store.activate(ALICE);
    await store.keep(ALICE, { carrierType: 'content', carrierId: 'C1', workId: 'W1', title: 't', publication: {} as never }, [
      { url: '/content/offline.content.C1/p1.png', response: new Response('x') }
    ]);
    await wipeOfflineCopies();
    expect(await held.env.caches.keys()).toEqual([]);
    const original = held.env.deleteKv;
    held.env.deleteKv = async () => {
      throw new Error('no storage');
    };
    await store.activate(ALICE);
    await expect(wipeOfflineCopies()).resolves.toBeUndefined();
    held.env.deleteKv = original;
  });
});

describe('the wired store', () => {
  // req: EF-LEC-012
  it('every change through offlineStore() is told to the screens (notifying is the wiring)', async () => {
    const heard = vi.fn();
    const stop = onOfflineChanged(heard);
    // the store the app wires, not a bare one: a change through it must be heard by the page and
    // the other tabs, else the list of `/hors-ligne` goes stale after an eviction
    await offlineStore().activate(ALICE);
    expect(heard).toHaveBeenCalledTimes(1);
    stop();
    await offlineStore().wipeAll();
    expect(heard).toHaveBeenCalledTimes(1); // stopped hearing: nothing more is told
  });
});

describe('guardOfflineSession (another profile signs in while /me fails)', () => {
  const cookie = (token: string) => void (document.cookie = `csrf=${token}`);

  // req: EF-LEC-012, ENF-SEC-010
  it('wipes the previous profile copies when the session is another one and nobody was named', async () => {
    const store = offlineStore();
    await store.activate(ALICE);
    cookie('tok-a');
    await store.bindSession('tok-a');
    await guardOfflineSession(null);
    expect(await store.activeProfile()).toBe(ALICE); // same session: kept
    cookie('tok-b'); // another profile signed in, and /me answered 503
    await guardOfflineSession(null);
    expect(await store.activeProfile()).toBeNull();
  });

  // req: EF-LEC-012
  it('the same profile in a new session is bound again, and a browser that cannot tell is left alone', async () => {
    const store = offlineStore();
    await store.activate(ALICE);
    cookie('tok-a');
    await store.bindSession('tok-a');
    cookie('tok-c');
    await guardOfflineSession(ALICE);
    expect(await store.sessionMatches('tok-c')).toBe(true);
    await store.wipeAll();
    await store.activate(ALICE); // nothing recorded
    await guardOfflineSession(null);
    expect(await store.activeProfile()).toBe(ALICE);
  });
});


describe('adoptSignedInProfile (a page opened before the application ran, such as the reader)', () => {
  // req: EF-LEC-012
  it('activates and binds the profile the server names when none is recorded', async () => {
    const store = offlineStore();
    document.cookie = 'csrf=tok-r';
    expect(await store.activeProfile()).toBeNull();
    expect(await adoptSignedInProfile(store, async () => ALICE)).toBe(ALICE);
    expect(await store.activeProfile()).toBe(ALICE);
    expect(await store.sessionMatches('tok-r')).toBe(true);
  });

  // req: EF-LEC-012
  it('does not ask the server when the recorded profile is already the one of the session', async () => {
    const store = offlineStore();
    await store.activate(ALICE);
    document.cookie = 'csrf=tok-s';
    await store.bindSession('tok-s');
    const ask = vi.fn(async () => 'someone-else');
    expect(await adoptSignedInProfile(store, ask)).toBe(ALICE);
    expect(ask).not.toHaveBeenCalled();
  });

  // req: EF-LEC-012
  it('is null when nobody is signed in or the server cannot say', async () => {
    const store = offlineStore();
    expect(await adoptSignedInProfile(store, async () => null)).toBeNull();
    expect(await adoptSignedInProfile(store, async () => { throw new Error('offline'); })).toBeNull();
    expect(await store.activeProfile()).toBeNull();
  });
});
