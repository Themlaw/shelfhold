import { render, screen, waitFor, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();
// no literal: gitleaks scans every commit
const NEW_PW = ['synthetic', 'profile', 'pw', '0047'].join('-');
const ADMIN_PW = ['synthetic', 'admin', 'pw', '0047'].join('-');
const profile = (id: string, username: string, role: string, extra: Record<string, unknown> = {}) => ({
  id, username, role, max_age_rating: null, can_rate: false, visibility: 'private',
  hide_unrated_remote: true, subject_filter: [], ...extra
});
const stale = () =>
  HttpResponse.json(
    {
      type: '/api/v1/problems/reauth-required', title: 'x', status: 401, code: 'reauth_required',
      auth_age_s: 2000, max_age_s: 900, reauth_methods: ['password']
    },
    { status: 401 }
  );
const forbidden = () =>
  HttpResponse.json(
    { type: '/api/v1/problems/forbidden', title: 'x', status: 403, code: 'forbidden' },
    { status: 403 }
  );

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = 'csrf=tok123';
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

let overview: Record<string, unknown> = { total_works: 0, steps: [], profiles: [] };
const list = (items: unknown[]) =>
  server.use(
    http.get(`${BASE}/api/v1/profiles`, () => HttpResponse.json({ items })),
    http.get(`${BASE}/api/v1/profiles/:id/source-policies`, () => HttpResponse.json({ items: [] })),
    http.get(`${BASE}/api/v1/profiles/overview`, () => HttpResponse.json(overview))
  );

describe('Profils', () => {
  // req: EF-USR-001
  it('lists the profiles and sends the password the admin typed, never one of its own', async () => {
    list([profile('p1', 'admin', 'admin')]);
    let body: Record<string, unknown> = {};
    server.use(
      http.post(`${BASE}/api/v1/profiles`, async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json(profile('p2', 'Lea', 'child', { max_age_rating: 10 }), { status: 201 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    expect(await screen.findByRole('button', { name: 'admin' })).toBeTruthy();
    await user.click(screen.getByRole('button', { name: 'Nouveau profil' }));
    await user.type(screen.getByLabelText("Nom d'utilisateur"), 'Lea');
    await user.type(screen.getByLabelText('Mot de passe du profil'), NEW_PW);
    expect((screen.getByLabelText('Mot de passe du profil') as HTMLInputElement).type).toBe('password');
    await user.selectOptions(screen.getByLabelText('Rôle'), 'child');
    await user.selectOptions(screen.getByLabelText(/Classification maximale des livres/), '10');
    await user.click(screen.getByRole('button', { name: 'Créer' }));
    await screen.findByRole('status');
    expect(body).toEqual({
      username: 'Lea', password: NEW_PW, role: 'child', max_age_rating: 10,
      can_rate: false
    });
  });

  // req: EF-USR-022
  it('asks for the password in place when the session is not fresh, then creates the profile', async () => {
    list([profile('p1', 'admin', 'admin')]);
    let posts = 0;
    server.use(
      http.post(`${BASE}/api/v1/profiles`, () => {
        posts += 1;
        return posts === 1 ? stale() : HttpResponse.json(profile('p2', 'Lea', 'member'), { status: 201 });
      }),
      http.post(`${BASE}/api/v1/auth/reauth`, () =>
        HttpResponse.json({ auth_time: 'now', csrf_token: 'tok456' })
      )
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Nouveau profil' }));
    await user.type(await screen.findByLabelText("Nom d'utilisateur"), 'Lea');
    await user.type(screen.getByLabelText('Mot de passe du profil'), NEW_PW);
    await user.click(screen.getByRole('button', { name: 'Créer' }));
    const dialog = await screen.findByLabelText('Mot de passe');
    await user.type(dialog, ADMIN_PW);
    await user.click(screen.getByRole('button', { name: /Confirmer/ }));
    await screen.findByText(/Profil créé\./);
    expect(posts).toBe(2);
  });

  // req: EF-USR-001, ENF-SEC-010
  it('shows nothing of the management to a member: the server refused the list', async () => {
    server.use(http.get(`${BASE}/api/v1/profiles`, forbidden));
    render(Page);
    expect(await screen.findByText(/réservés à l'administrateur/)).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Créer' })).toBeNull();
    expect(screen.queryByLabelText("Nom d'utilisateur")).toBeNull();
  });

  // req: EF-USR-016
  it('test_visibility_setting_ui: changes the visibility of a profile through the server', async () => {
    list([profile('p2', 'Lea', 'member')]);
    let put: { url: string; body: unknown } | null = null;
    server.use(
      http.put(`${BASE}/api/v1/profiles/p2/visibility`, async ({ request }) => {
        put = { url: new URL(request.url).pathname, body: await request.json() };
        return HttpResponse.json({ visibility: 'household' });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Lea' }));
    const li = await screen.findByTestId('profile-editor');
    await user.selectOptions(within(li).getByLabelText('Visibilité'), 'household');
    await screen.findByText('Enregistré.');
    expect(put).toEqual({ url: '/api/v1/profiles/p2/visibility', body: { visibility: 'household' } });
  });

  // req: ENF-I18N-001, EF-USR-006
  it('sets the language of a child profile, and offers it for no adult profile', async () => {
    list([profile('p3', 'Max', 'child', { max_age_rating: 7, language: 'fr' }), profile('p4', 'Eve', 'member')]);
    let put: { url: string; body: unknown } | null = null;
    server.use(
      http.put(`${BASE}/api/v1/profiles/p3/language`, async ({ request }) => {
        put = { url: new URL(request.url).pathname, body: await request.json() };
        return HttpResponse.json({ profile_id: 'p3', language: 'en' });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Eve' }));
    expect(screen.queryByLabelText("Langue de l'interface")).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Max' }));
    const editor = await screen.findByTestId('profile-editor');
    const select = within(editor).getByLabelText("Langue de l'interface") as HTMLSelectElement;
    expect(select.value).toBe('fr');
    await user.selectOptions(select, 'en');
    await screen.findByText('Enregistré.');
    expect(put).toEqual({ url: '/api/v1/profiles/p3/language', body: { language: 'en' } });
  });

  // req: EF-USR-001
  it('changes the age ceiling and the rating right of a profile', async () => {
    list([profile('p3', 'Max', 'child', { max_age_rating: 7 })]);
    let patched: unknown = null;
    server.use(
      http.patch(`${BASE}/api/v1/profiles/p3`, async ({ request }) => {
        patched = await request.json();
        return HttpResponse.json(profile('p3', 'Max', 'child', { max_age_rating: 12 }));
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Max' }));
    const li = await screen.findByTestId('profile-editor');
    // the rule of ages: a ceiling of 7 has a mark of its own, and 12+ is one click away
    expect(within(li).getByRole('radio', { name: '7+' })).toBeChecked();
    await user.click(within(li).getByRole('radio', { name: '12+' }));
    await screen.findByText('Enregistré.');
    expect(patched).toEqual({ max_age_rating: 12 });
  });

  // req: EF-USR-001
  it('reads and sets the policy of a profile for a source', async () => {
    list([profile('p3', 'Max', 'child', { max_age_rating: 7 })]);
    let put: unknown = null;
    server.use(
      http.get(`${BASE}/api/v1/profiles/p3/source-policies`, () =>
        HttpResponse.json({ items: [{ source_key: 'gutenberg', policy: 'request', effective: 'request' }] })
      ),
      http.put(`${BASE}/api/v1/profiles/p3/source-policies/gutenberg`, async ({ request }) => {
        put = await request.json();
        return HttpResponse.json({ source_key: 'gutenberg', policy: 'forbidden', effective: 'forbidden' });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Max' }));
    const li = await screen.findByTestId('profile-editor');
    expect(await within(li).findByText('Politique : gutenberg')).toBeTruthy();
    expect(within(li).getByRole('radio', { name: 'Demander' })).toBeChecked();
    await user.click(within(li).getByRole('radio', { name: 'Interdit' }));
    await screen.findByText('Enregistré.');
    expect(put).toEqual({ policy: 'forbidden' });
  });

  // req: EF-USR-001
  it('removes a profile after the server accepted', async () => {
    list([profile('p2', 'Lea', 'member')]);
    let deleted = false;
    server.use(
      http.delete(`${BASE}/api/v1/profiles/p2`, () => {
        deleted = true;
        return new HttpResponse(null, { status: 204 });
      })
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Lea' }));
    const li = await screen.findByTestId('profile-editor');
    await user.click(within(li).getByRole('button', { name: 'Supprimer' }));
    await user.click(await screen.findByRole('button', { name: 'Supprimer le profil' }));
    await screen.findByText('Profil supprimé.');
    expect(deleted).toBe(true);
  });

  // req: EF-USR-001
  it('keeps one editor open at a time and one danger zone, for the chosen profile', async () => {
    list([profile('p1', 'admin', 'admin'), profile('p2', 'Lea', 'member'), profile('p3', 'Max', 'child', { max_age_rating: 7 })]);
    render(Page);
    const user = userEvent.setup();
    const editor = await screen.findByTestId('profile-editor');
    expect(within(editor).getByRole('heading', { name: 'admin' })).toBeTruthy();
    expect(screen.getAllByText('Zone dangereuse')).toHaveLength(1);
    await user.click(screen.getByRole('button', { name: 'Max' }));
    expect(within(screen.getByTestId('profile-editor')).getByRole('heading', { name: 'Max' })).toBeTruthy();
    expect(screen.getAllByTestId('profile-editor')).toHaveLength(1);
    expect(screen.getAllByText('Zone dangereuse')).toHaveLength(1);
    await user.click(screen.getByRole('button', { name: 'Nouveau profil' }));
    expect(screen.queryByTestId('profile-editor')).toBeNull();
    expect(screen.getByLabelText("Nom d'utilisateur")).toBeTruthy();
  });

  // req: EF-USR-001
  it('prints the works per mark of the age rule, and the last reading and e-readers of each profile', async () => {
    overview = {
      total_works: 120,
      steps: [{ ceiling: 0, works: 4 }, { ceiling: 10, works: 30 }, { ceiling: 12, works: 55 }, { ceiling: 13, works: 70 }, { ceiling: 16, works: 90 }, { ceiling: 18, works: 110 }],
      profiles: [
        { profile_id: 'p1', username: 'admin', role: 'admin', max_age_rating: null, works: 120, last_read: { at: '2026-11-20T10:00:00Z', work_id: 'w1', edition_id: 'e1', title: 'Une série d’essai' }, devices: [{ id: 'd1', label: 'Liseuse du salon', kind: 'kobo', last_seen_at: null }] },
        { profile_id: 'p2', username: 'Lea', role: 'child', max_age_rating: 10, works: 30, last_read: null, devices: [] }
      ]
    };
    list([profile('p1', 'admin', 'admin'), profile('p2', 'Lea', 'child', { max_age_rating: 10 })]);
    render(Page);
    const user = userEvent.setup();
    const register = await screen.findByRole('table');
    expect(await within(register).findByText('Une série d’essai')).toBeTruthy();
    expect(within(register).getByText('Liseuse du salon')).toBeTruthy();
    // a profile that read nothing and has no e-reader: nothing is written for it
    const lea = within(register).getByRole('button', { name: 'Lea' }).closest('tr') as HTMLElement;
    expect(within(lea).queryByText('Une série d’essai')).toBeNull();
    await user.click(within(register).getByRole('button', { name: 'Lea' }));
    const scale = await screen.findByRole('group', { name: 'Classification maximale des livres' });
    expect(within(scale).getByText('30')).toBeTruthy();
    expect(within(scale).getByText('120')).toBeTruthy();
  });

  // req: EF-USR-015, EF-BIB-055
  it('tells the admin how many books are hidden from a child because they are not rated, with the way to rate them', async () => {
    overview = {
      total_works: 17,
      unrated_works: 17,
      steps: [{ ceiling: 0, works: 0 }],
      profiles: [{ profile_id: 'p2', username: 'Lou', role: 'child', max_age_rating: 0, works: 0, last_read: null, devices: [] }]
    };
    list([profile('p1', 'admin', 'admin'), profile('p2', 'Lou', 'child', { max_age_rating: 0 })]);
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Lou' }));
    expect(await screen.findByText('17 livres sont cachés à Lou parce qu’ils ne sont pas classés.')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Classer ces livres' }).getAttribute('href')).toBe('/a-classer');
  });

  // req: EF-USR-006, EF-EXP-046
  it('tells the admin how many rated books a child cannot see because they are on no shelf, with the way to shelve them', async () => {
    overview = {
      total_works: 17,
      unrated_works: 0,
      unshelved_works: 17,
      steps: [{ ceiling: 0, works: 0 }],
      profiles: [{ profile_id: 'p2', username: 'Lou', role: 'child', max_age_rating: 0, works: 0, last_read: null, devices: [] }]
    };
    list([profile('p1', 'admin', 'admin'), profile('p2', 'Lou', 'child', { max_age_rating: 0 })]);
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Lou' }));
    expect(
      await screen.findByText('17 livres classés sont cachés à Lou parce qu’ils ne sont rangés sur aucune étagère.')
    ).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Ranger ces livres' }).getAttribute('href')).toBe('/a-ranger');
    expect(screen.queryByRole('link', { name: 'Classer ces livres' })).toBeNull();
  });

  // req: EF-USR-015, EF-BIB-055
  it('says nothing of unrated books when there are none', async () => {
    overview = {
      total_works: 3, unrated_works: 0, steps: [],
      profiles: [{ profile_id: 'p2', username: 'Lou', role: 'child', max_age_rating: 10, works: 3, last_read: null, devices: [] }]
    };
    list([profile('p1', 'admin', 'admin'), profile('p2', 'Lou', 'child', { max_age_rating: 10 })]);
    render(Page);
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Lou' }));
    await screen.findByTestId('profile-editor');
    expect(screen.queryByRole('link', { name: 'Classer ces livres' })).toBeNull();
    expect(screen.queryByRole('link', { name: 'Ranger ces livres' })).toBeNull();
  });

  // req: EF-USR-001
  it('keeps the screen when the overview cannot be read: no figure, no error', async () => {
    list([profile('p1', 'Lea', 'child', { max_age_rating: 10 })]);
    server.use(http.get(`${BASE}/api/v1/profiles/overview`, () => HttpResponse.json({ title: 'x', status: 500, code: 'internal' }, { status: 500 })));
    render(Page);
    const scale = await screen.findByRole('group', { name: 'Classification maximale des livres' });
    expect(within(scale).getAllByRole('radio').length).toBeGreaterThan(0);
    expect(screen.queryByRole('alert')).toBeNull();
  });

  // req: EF-USR-001
  it('shows the password rule before submit and marks the field on a short password', async () => {
    list([profile('p1', 'admin', 'admin')]);
    server.use(
      http.post(`${BASE}/api/v1/profiles`, () =>
        HttpResponse.json(
          { type: '/api/v1/problems/profile_refused', title: 'x', status: 400, code: 'profile_refused', reason: 'password_too_short' },
          { status: 400 }
        )
      )
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Nouveau profil' }));
    expect(screen.getByText(/Au moins 10 caractères/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Nom d'utilisateur"), 'Lea');
    await user.type(screen.getByLabelText('Mot de passe du profil'), 'abc');
    await user.click(screen.getByRole('button', { name: 'Créer' }));
    const input = await screen.findByLabelText('Mot de passe du profil');
    expect(input).toHaveAttribute('aria-invalid', 'true');
    const described = input.getAttribute('aria-describedby') ?? '';
    expect(described.split(' ').some((id) => document.getElementById(id)?.textContent?.includes('10 caractères minimum'))).toBe(true);
    // told once, under the field; near the button only a short summary, not the same sentence again
    const form = input.closest('form') as HTMLElement;
    expect(within(form).getAllByText(/Mot de passe trop court/)).toHaveLength(1);
    expect(within(form).getByRole('alert')).toHaveTextContent('Corrigez les champs signalés');
  });

  // req: EF-USR-001
  it('puts the new form in view with the focus on its first field', async () => {
    list([profile('p1', 'admin', 'admin')]);
    const scrolled = vi.fn();
    Element.prototype.scrollIntoView = scrolled;
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Nouveau profil' }));
    await waitFor(() => expect(screen.getByLabelText("Nom d'utilisateur")).toHaveFocus());
    expect(scrolled).toHaveBeenCalled();
  });

  // req: EF-USR-001
  it('explains that the ceiling is not the child’s age, and tells the sign-in name after the creation', async () => {
    list([profile('p1', 'admin', 'admin')]);
    server.use(
      http.post(`${BASE}/api/v1/profiles`, () => HttpResponse.json(profile('p2', 'Lea', 'child', { max_age_rating: 11 }), { status: 201 }))
    );
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Nouveau profil' }));
    // an adult has no ceiling: the text says so, and a child's says it is not their age
    expect(screen.getByText(/aucun plafond d’âge/)).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('Rôle'), 'child');
    expect(screen.getByText(/Ce n’est pas l’âge de l’enfant/)).toBeInTheDocument();
    expect(screen.queryByText(/aucun plafond d’âge/)).toBeNull();
    await user.selectOptions(screen.getByLabelText(/Classification maximale/), '10');
    await user.type(screen.getByLabelText("Nom d'utilisateur"), 'Lea');
    await user.type(screen.getByLabelText('Mot de passe du profil'), NEW_PW);
    await user.click(screen.getByRole('button', { name: 'Créer' }));
    const done = await screen.findByRole('status');
    expect(done).toHaveTextContent("Nom d'utilisateur : Lea");
    // told right under the table, next to the row it is about
    expect(screen.getByRole('table').compareDocumentPosition(done) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  // req: EF-USR-001
  it('says what the small numbers under the scale are', async () => {
    list([profile('p1', 'Lea', 'child', { max_age_rating: 10 })]);
    render(Page);
    await screen.findByRole('group', { name: 'Classification maximale des livres' });
    expect(screen.getByText(/nombre de livres/)).toBeInTheDocument();
  });

  // req: EF-USR-001
  it('proposes a member by default, never an administrator', async () => {
    list([profile('p1', 'admin', 'admin')]);
    render(Page);
    await userEvent.click(await screen.findByRole('button', { name: 'Nouveau profil' }));
    expect((screen.getByLabelText('Rôle') as HTMLSelectElement).value).toBe('member');
  });

  // req: EF-USR-001
  it('tells every complaint at the first submit, and asks a child for a ceiling from a list', async () => {
    list([profile('p1', 'admin', 'admin')]);
    let posts = 0;
    server.use(http.post(`${BASE}/api/v1/profiles`, () => { posts += 1; return HttpResponse.json({}, { status: 500 }); }));
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Nouveau profil' }));
    await user.selectOptions(screen.getByLabelText('Rôle'), 'child');
    await user.type(screen.getByLabelText('Mot de passe du profil'), 'court');
    await user.click(screen.getByRole('button', { name: 'Créer' }));
    expect(await screen.findByText('Indiquez un nom.')).toBeInTheDocument();
    expect(screen.getByText(/Mot de passe trop court/)).toBeInTheDocument();
    expect(screen.getByText('Choisissez un âge pour un profil enfant.')).toBeInTheDocument();
    expect(posts).toBe(0);
    // the ceiling is a list of marks, the same as the approval sheet, not a free number
    const ceiling = screen.getByLabelText(/Classification maximale/) as HTMLSelectElement;
    expect(ceiling.tagName).toBe('SELECT');
    expect([...ceiling.options].map((o) => o.textContent)).toEqual([
      'Choisir un âge',
      'Tous publics (jusqu’à 9 ans)',
      '10+ (10 et 11 ans)',
      '12+ (12 ans)',
      '13+ (de 13 à 15 ans)',
      '16+ (16 et 17 ans)',
      '18+ (dès 18 ans)'
    ]);
    expect(screen.getByText(/Pour un enfant de 8 ans, choisissez « Tous publics »/)).toBeInTheDocument();
    // a correction takes its complaint away
    await user.type(screen.getByLabelText("Nom d'utilisateur"), 'Lea');
    expect(screen.queryByText('Indiquez un nom.')).toBeNull();
  });

  // req: EF-USR-001
  it('warns, without blocking, of a name that differs from a profile only by case or accents', async () => {
    list([profile('p1', 'Léo', 'member')]);
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Nouveau profil' }));
    await user.type(screen.getByLabelText("Nom d'utilisateur"), 'leo');
    expect(screen.getByText(/Il existe déjà un profil « Léo »/)).toBeInTheDocument();
    await user.clear(screen.getByLabelText("Nom d'utilisateur"));
    await user.type(screen.getByLabelText("Nom d'utilisateur"), 'Lea');
    expect(screen.queryByText(/Il existe déjà un profil/)).toBeNull();
  });

  // req: EF-USR-001
  it('closes and empties the form after a creation, password included, and scrolls to the new row', async () => {
    list([profile('p1', 'admin', 'admin')]);
    server.use(
      http.post(`${BASE}/api/v1/profiles`, () => {
        list([profile('p1', 'admin', 'admin'), profile('p2', 'Lea', 'member')]);
        return HttpResponse.json(profile('p2', 'Lea', 'member'), { status: 201 });
      })
    );
    const scrolled = vi.fn();
    Element.prototype.scrollIntoView = scrolled;
    render(Page);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Nouveau profil' }));
    await user.type(screen.getByLabelText("Nom d'utilisateur"), 'Lea');
    await user.type(screen.getByLabelText('Mot de passe du profil'), NEW_PW);
    await user.click(screen.getByRole('button', { name: 'Créer' }));
    await screen.findByText(/Profil créé\./);
    expect(screen.queryByLabelText('Mot de passe du profil')).toBeNull();
    // opened again, nothing is left of the last one
    await user.click(screen.getByRole('button', { name: 'Nouveau profil' }));
    expect((screen.getByLabelText("Nom d'utilisateur") as HTMLInputElement).value).toBe('');
    expect((screen.getByLabelText('Mot de passe du profil') as HTMLInputElement).value).toBe('');
    expect((screen.getByLabelText('Rôle') as HTMLSelectElement).value).toBe('member');
    await waitFor(() =>
      expect(scrolled.mock.contexts.some((row) => (row as HTMLElement).dataset?.profile === 'p2')).toBe(true)
    );
  });
});
