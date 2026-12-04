import { describe, expect, it, vi } from 'vitest';
import { STORAGE_KEY } from '#lib/themes/index.ts';
import { setUiLanguage, t } from '#lib/i18n/index.ts';
import { load } from './+layout.ts';

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });

function fetcher(routes: Record<string, () => Response>) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const path = String(input);
    const route = routes[path];
    if (!route) throw new Error(`unexpected ${path}`);
    return route();
  });
}

describe('root layout load', () => {
  // req: ENF-LEG-012
  it('reads the source address, signed in or not', async () => {
    const fetch = fetcher({
      '/api/v1/source': () => json({ source_url: 'https://example.org/src' }),
      '/api/v1/me/preferences': () => json({ title: 'x', status: 401 }, 401)
    });
    const data = await load({ fetch } as never);
    expect(data).toMatchObject({ sourceUrl: 'https://example.org/src', appearance: null });
  });

  // req: EF-UX-005
  it('reads the navigation of the signed-in role from /api/v1/me, and none for nobody', async () => {
    const signedIn = fetcher({
      '/api/v1/source': () => json({ source_url: 'https://example.org/src' }),
      '/api/v1/me/preferences': () => json({}, 401),
      '/api/v1/me': () => json({ role: 'member', nav: ['home', 'search', 7, 'requests'] })
    });
    expect((await load({ fetch: signedIn } as never)).nav).toEqual(['home', 'search', 'requests']);
    const nobody = fetcher({
      '/api/v1/source': () => json({}, 200),
      '/api/v1/me/preferences': () => json({}, 401),
      '/api/v1/me': () => json({ status: 401 }, 401)
    });
    expect((await load({ fetch: nobody } as never)).nav).toEqual([]);
  });

  // req: EF-UX-012
  it('asks nobody for preferences that would answer 401 before sign-in', async () => {
    const nobody = fetcher({
      '/api/v1/source': () => json({}, 200),
      '/api/v1/me': () => json({ status: 401 }, 401),
      '/api/v1/setup/status': () => json({ needs_admin: false })
    });
    await load({ fetch: nobody, url: new URL('http://x/login'), navigate: () => undefined } as never);
    expect(nobody.mock.calls.map(([path]) => String(path))).not.toContain('/api/v1/me/preferences');
  });

  // req: ENF-LEG-012
  it('does not fail the screen when the address cannot be read', async () => {
    const fetch = fetcher({
      '/api/v1/source': () => json({}, 500),
      '/api/v1/me/preferences': () => json({}, 500)
    });
    expect(await load({ fetch } as never)).toMatchObject({ sourceUrl: null, appearance: null });
  });

  // req: EF-UX-012
  it('reads the stored preference of a signed-in user and remembers it for the next boot', async () => {
    localStorage.clear();
    const fetch = fetcher({
      '/api/v1/source': () => json({ source_url: 'https://example.org/src' }),
      '/api/v1/me': () => json({ role: 'member', nav: [] }),
      '/api/v1/me/preferences': () =>
        json({ theme: 'bibliotheque', chosen_theme: null, color_scheme: 'dark' })
    });
    const data = await load({ fetch } as never);
    expect(data.appearance).toEqual({ theme: 'bibliotheque', colorScheme: 'dark' });
    expect(JSON.parse(localStorage.getItem(STORAGE_KEY)!)).toEqual({
      theme: 'bibliotheque',
      colorScheme: 'dark'
    });
  });

  // req: EF-UX-012, ENF-SEC-004
  it('ignores a theme the client does not know', async () => {
    localStorage.clear();
    const fetch = fetcher({
      '/api/v1/source': () => json({ source_url: 'https://example.org/src' }),
      '/api/v1/me': () => json({ role: 'member', nav: [] }),
      '/api/v1/me/preferences': () =>
        json({ theme: '"><script>', chosen_theme: null, color_scheme: 'neon' })
    });
    const data = await load({ fetch } as never);
    expect(data.appearance).toEqual({ theme: 'bibliotheque', colorScheme: 'auto' });
  });

  // req: ENF-UX-001, EF-UX-001
  it('sends a new instance, from any screen, to the account screen of the wizard', async () => {
    const fetch = fetcher({
      '/api/v1/setup/status': () => json({ needs_admin: true, token_configured: true })
    });
    for (const path of ['/', '/bibliotheque', '/assistant']) {
      await expect(load({ fetch, url: new URL(`http://x${path}`) } as never)).rejects.toMatchObject({
        status: 307,
        location: '/assistant/compte'
      });
    }
  });

  // req: ENF-UX-001
  it('leaves the wizard screens alone on a new instance and the rest alone on an instance with its admin', async () => {
    const fresh = fetcher({
      '/api/v1/setup/status': () => json({ needs_admin: true, token_configured: true })
    });
    await expect(
      load({ fetch: fresh, url: new URL('http://x/assistant/compte') } as never)
    ).resolves.toBeDefined();
    const settled = fetcher({
      '/api/v1/setup/status': () => json({ needs_admin: false, token_configured: true })
    });
    await expect(load({ fetch: settled, url: new URL('http://x/') } as never)).resolves.toBeDefined();
  });

  // req: ENF-SEC-010
  it('sends a visitor to the plain sign-in page, asking to come back, and draws nothing of the house', async () => {
    const visitor = fetcher({
      '/api/v1/source': () => json({ source_url: 'https://example.test/src' }),
      '/api/v1/me/preferences': () => json({}, 401),
      '/api/v1/me': () => json({ status: 401 }, 401),
      '/api/v1/setup/status': () => json({ needs_admin: false })
    });
    const navigate = vi.fn();
    const data = await load({ fetch: visitor, url: new URL('http://x/bibliotheque?tri=titre'), navigate } as never);
    expect(navigate).toHaveBeenCalledWith('/login?next=' + encodeURIComponent('/bibliotheque?tri=titre'));
    expect(data.signedOut).toBe(true);
    const home = vi.fn();
    await load({ fetch: visitor, url: new URL('http://x/'), navigate: home } as never);
    expect(home).toHaveBeenCalledWith('/login');
  });

  // req: ENF-SEC-010
  it('does not send anybody away when the network fails, nor a signed-in profile, nor a new instance', async () => {
    const navigate = vi.fn();
    const offline = vi.fn(async () => {
      throw new TypeError('network');
    });
    expect((await load({ fetch: offline, url: new URL('http://x/'), navigate } as never)).signedOut).toBe(false);
    const member = fetcher({
      '/api/v1/source': () => json({}),
      '/api/v1/me/preferences': () => json({}),
      '/api/v1/me': () => json({ role: 'member', nav: ['home'] })
    });
    expect((await load({ fetch: member, url: new URL('http://x/'), navigate } as never)).signedOut).toBe(false);
    expect(navigate).not.toHaveBeenCalled();
  });

  // req: ENF-SEC-010
  it('answers the guessed addresses: the sign-in page and the search screen, with its query', async () => {
    const visitor = fetcher({
      '/api/v1/me': () => json({ status: 401 }, 401),
      '/api/v1/setup/status': () => json({ needs_admin: false })
    });
    const navigate = vi.fn();
    await load({ fetch: visitor, url: new URL('http://x/connexion'), navigate } as never);
    expect(navigate).toHaveBeenCalledWith('/login');
    await expect(
      load({ fetch: visitor, url: new URL('http://x/recherche?q=verne'), navigate } as never)
    ).rejects.toMatchObject({ status: 307, location: '/chercher?q=verne' });
  });

  // req: ENF-UX-001
  it('does not ask for the status of the instance once somebody is signed in', async () => {
    const fetch = fetcher({
      '/api/v1/source': () => json({}, 200),
      '/api/v1/me/preferences': () => json({ language: 'fr' }, 200),
      '/api/v1/me': () => json({ role: 'admin', nav: [] }),
      '/api/v1/setup/status': () => json({ needs_admin: true })
    });
    await expect(load({ fetch, url: new URL('http://x/') } as never)).resolves.toBeDefined();
    expect(fetch.mock.calls.map((c) => String(c[0]))).not.toContain('/api/v1/setup/status');
  });

  // req: ENF-UX-001
  it('reads the address untracked, so that a navigation does not run the reads again', async () => {
    const fetch = fetcher({ '/api/v1/setup/status': () => json({ needs_admin: false }) });
    const untrack = vi.fn(<T,>(fn: () => T) => fn());
    await load({ fetch, url: new URL('http://x/bibliotheque'), untrack } as never);
    expect(untrack).toHaveBeenCalled();
  });
});

describe('root layout load: the session of the offline copies (M5 L16b)', () => {
  const base = { '/api/v1/source': () => json({}), '/api/v1/me/preferences': () => json({}, 401) };

  // req: EF-LEC-012, ENF-SEC-010
  it('says the session was refused (401, 403) so that the copies go; a network failure is not that', async () => {
    for (const status of [401, 403]) {
      const data = await load({ fetch: fetcher({ ...base, '/api/v1/me': () => json({}, status), '/api/v1/setup/status': () => json({}) }) } as never);
      expect(data).toMatchObject({ sessionLost: true, profileId: null });
    }
    const down = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input) === '/api/v1/me') throw new TypeError('offline');
      return String(input) === '/api/v1/source' ? json({}) : json({}, 401);
    });
    const data = await load({ fetch: down, url: new URL('http://x/chercher') } as never).catch(() => null);
    expect(data?.sessionLost ?? false).toBe(false);
  });

  // req: EF-LEC-012
  it('hands over the profile that owns the copies', async () => {
    const data = await load({ fetch: fetcher({ ...base, '/api/v1/me': () => json({ id: 'P1', nav: [] }) }) } as never);
    expect(data).toMatchObject({ profileId: 'P1', sessionLost: false });
  });
});

describe('root layout load sets the language before any render', () => {
  const nobody = () =>
    fetcher({
      '/api/v1/source': () => json({}, 200),
      '/api/v1/me/preferences': () => json({}, 401),
      '/api/v1/me': () => json({ status: 401 }, 401),
      '/api/v1/setup/status': () => json({ needs_admin: false })
    });

  // req: ENF-I18N-001
  it('speaks the language of the instance before sign-in, not the one of the browser', async () => {
    setUiLanguage('fr');
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['fr-FR', 'fr']);
    const fetch = fetcher({
      '/api/v1/source': () => json({}, 200),
      '/api/v1/me': () => json({ status: 401 }, 401),
      '/api/v1/setup/status': () => json({ needs_admin: false, language: 'en' })
    });
    const data = await load({ fetch, url: new URL('http://x/assistant/compte') } as never);
    expect(data.language).toBe('en');
    expect(t('admin.wizard.title')).toBe('Setup');
    vi.restoreAllMocks();
  });

  // req: ENF-I18N-001
  it('falls back to the language of the instance for a profile that has none', async () => {
    setUiLanguage('fr');
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['fr-FR']);
    const fetch = fetcher({
      '/api/v1/source': () => json({}, 200),
      '/api/v1/me/preferences': () => json({ theme: 'bibliotheque' }),
      '/api/v1/me': () => json({ role: 'member', nav: [] }),
      '/api/v1/setup/status': () => json({ needs_admin: false, language: 'en' })
    });
    const data = await load({ fetch } as never);
    expect(data.language).toBe('en');
    vi.restoreAllMocks();
  });

  // req: ENF-I18N-001
  it('speaks the browser language at once when the status gives no language', async () => {
    setUiLanguage('fr');
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['en-US', 'en']);
    const data = await load({ fetch: nobody(), url: new URL('http://x/assistant/compte') } as never);
    expect(data.language).toBe('en');
    expect(t('admin.wizard.title')).toBe('Setup');
    vi.restoreAllMocks();
  });

  // req: ENF-I18N-001
  it('lets the profile preference win over the browser', async () => {
    setUiLanguage('en');
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['en-US']);
    const fetch = fetcher({
      '/api/v1/source': () => json({}, 200),
      '/api/v1/me/preferences': () => json({ language: 'fr' }),
      '/api/v1/me': () => json({ role: 'admin', nav: [] })
    });
    const data = await load({ fetch } as never);
    expect(data.language).toBe('fr');
    expect(t('admin.wizard.title')).toBe('Configuration');
    vi.restoreAllMocks();
  });
});

describe('the getting-started count of the root layout', () => {
  const as = (role: string, steps?: () => Response) =>
    fetcher({
      '/api/v1/source': () => json({}, 200),
      '/api/v1/me/preferences': () => json({}, 200),
      '/api/v1/me': () => json({ role, nav: ['home', 'settings'] }),
      ...(steps ? { '/api/v1/setup/steps': steps } : {})
    });

  // req: EF-UX-001
  it('reads the steps left for the administrator, for the table of contents', async () => {
    const data = await load({ fetch: as('admin', () => json({ steps: [], remaining: 4 })) } as never);
    expect(data.setupRemaining).toBe(4);
  });

  // req: EF-UX-001
  it('does not ask a member, and a failed read is no reason to fail the screen', async () => {
    const fetch = as('member', () => json({ steps: [], remaining: 9 }));
    expect((await load({ fetch } as never)).setupRemaining).toBe(0);
    expect(fetch).not.toHaveBeenCalledWith('/api/v1/setup/steps');
    expect((await load({ fetch: as('admin', () => json({}, 500)) } as never)).setupRemaining).toBe(0);
  });
});

describe('the first-run screen speaks French unless the browser prefers English', () => {
  const nobody = () =>
    fetcher({
      '/api/v1/source': () => json({}, 200),
      '/api/v1/me/preferences': () => json({}, 401),
      '/api/v1/me': () => json({ status: 401 }, 401),
      '/api/v1/setup/status': () => json({ needs_admin: true })
    });
  const speak = async (languages: string[]) => {
    setUiLanguage('en');
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(languages);
    try {
      await load({ fetch: nobody(), url: new URL('http://x/assistant/compte') } as never);
    } finally {
      vi.restoreAllMocks();
    }
    return t('admin.wizard.compte.title');
  };

  // req: ENF-I18N-001
  it('in French for a French browser, an unknown language or no list at all', async () => {
    expect(await speak(['fr-FR', 'fr'])).toBe('Votre compte');
    expect(await speak(['de-DE'])).toBe('Votre compte');
    expect(await speak([])).toBe('Votre compte');
  });

  // req: ENF-I18N-001
  it('in English only when English comes first in the list of the browser', async () => {
    expect(await speak(['en-US', 'fr'])).toBe('Your account');
    expect(await speak(['de-DE', 'fr-CA'])).toBe('Votre compte');
  });
});

