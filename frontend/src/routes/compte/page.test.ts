import { render, screen, within } from '@testing-library/svelte';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { client } from '#lib/api/client.gen.ts';
import Page from './+page.svelte';

const BASE = 'http://shelfhold.test';
const server = setupServer();
const session = (id: string, current: boolean) => ({
  id,
  device: 'Chrome · Linux',
  ip: '127.0.0.1',
  current,
  auth_time: '2026-11-30T10:00:00Z',
  created_at: '2026-11-30T10:00:00Z',
  last_seen_at: '2026-11-30T10:05:00Z',
  remember: false
});
const as = (role: string, others = 1) =>
  server.use(
    http.get(`${BASE}/api/v1/me`, () => HttpResponse.json({ id: 'u1', role, username: 'x', nav: [], can_change_password: role !== 'child' })),
    http.get(`${BASE}/api/v1/auth/sessions`, () =>
      HttpResponse.json({ items: [session('s1', true), ...Array.from({ length: others }, (_, i) => session(`o${i}`, false))] })
    )
  );
const named = (id: string, device: string, current = false) => ({ ...session(id, current), device });
const serve = (items: unknown[]) =>
  server.use(
    http.get(`${BASE}/api/v1/me`, () => HttpResponse.json({ id: 'u1', role: 'member', username: 'x', nav: [], can_change_password: true })),
    http.get(`${BASE}/api/v1/auth/sessions`, () => HttpResponse.json({ items })),
    http.get(`${BASE}/api/v1/household`, () => HttpResponse.json({ admins: ['Camille'], children: [] }))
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

describe('Compte et sécurité', () => {
  // req: EF-USR-006, EF-USR-021
  it('does not offer a child to change her password, and does not show her an address', async () => {
    as('child');
    render(Page);
    expect(await screen.findByText('C’est un parent qui change ton mot de passe. Demande-lui.')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Changer le mot de passe' })).toBeNull();
    expect(document.body.textContent).not.toContain('127.0.0.1');
    // one other device: the singular, never « les 1 autre session »
    expect(screen.getByRole('button', { name: 'Fermer l’autre session' })).toBeInTheDocument();
  });

  // req: EF-USR-021
  it('tells two browsers of the same name apart: this device, the last activity and the day it was opened', async () => {
    as('member');
    server.use(http.get(`${BASE}/api/v1/household`, () => HttpResponse.json({ admins: ['Camille'], children: [] })));
    render(Page);
    const list = await screen.findByTestId('sessions');
    const rows = within(list).getAllByRole('listitem');
    expect(rows).toHaveLength(2);
    expect(within(rows[0]!).getByText('Cet appareil')).toBeInTheDocument();
    expect(within(rows[1]!).queryByText('Cet appareil')).toBeNull();
    for (const row of rows) {
      expect(row).toHaveTextContent(/Dernière activité : /);
      expect(row).toHaveTextContent(/ouverte le /);
    }
  });

  // req: EF-USR-021
  it('offers an adult the password change, and counts the other sessions in the plural', async () => {
    as('member', 3);
    server.use(http.get(`${BASE}/api/v1/household`, () => HttpResponse.json({ admins: ['Camille'], children: [] })));
    render(Page);
    expect(await screen.findByRole('link', { name: 'Changer le mot de passe' })).toHaveAttribute('href', '/compte/mot-de-passe');
    expect(screen.getByRole('button', { name: 'Fermer les 3 autres sessions' })).toBeInTheDocument();
    expect(screen.getAllByText(/127\.0\.0\.1/).length).toBeGreaterThan(0);
  });

  // req: EF-USR-005, EF-USR-006
  it('tells a parent who is not the administrator who settles what the children see, and what each sees', async () => {
    as('member');
    server.use(
      http.get(`${BASE}/api/v1/household`, () =>
        HttpResponse.json({
          admins: ['Camille'],
          children: [
            { username: 'Lou', max_age_rating: 0, works: 0 },
            { username: 'Max', max_age_rating: 13, works: 12 }
          ]
        })
      )
    );
    render(Page);
    const house = await screen.findByRole('region', { name: 'Les enfants de la maison' });
    expect(within(house).getByText('Camille règle ce que voient les enfants.')).toBeInTheDocument();
    expect(within(house).getByText(/Ne voit aucun livre pour l’instant\. Âge conseillé autorisé : Tous publics\./)).toBeInTheDocument();
    expect(within(house).getByText(/Voit 12 livres\. Âge conseillé autorisé : 13\+\./)).toBeInTheDocument();
    // no jargon, and the person to ask is named
    expect(house).not.toHaveTextContent(/plafond/i);
    expect(within(house).getByText(/adressez-vous à Camille, qui administre la bibliothèque/)).toBeInTheDocument();
    // nothing to change here: no field, no button
    expect(within(house).queryAllByRole('button')).toHaveLength(0);
  });

  // req: EF-USR-005
  it('does not ask for the household when the reader is a child or the administrator', async () => {
    as('admin'); // an unhandled call to /household would fail the test
    render(Page);
    await screen.findByRole('link', { name: 'Changer le mot de passe' });
    expect(screen.queryByRole('region', { name: 'Les enfants de la maison' })).toBeNull();
  });

  // req: EF-UX-009
  it('names the device on each close button, and says "other session" in the singular', async () => {
    serve([named('s1', 'Firefox · Linux', true), named('s2', 'Chrome · Android')]);
    render(Page);
    expect(await screen.findByRole('button', { name: 'Fermer la session de Chrome · Android' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Fermer l’autre session' })).toBeInTheDocument();
    expect(screen.queryByText(/Fermer les 1/)).toBeNull();
  });

  // req: EF-UX-009
  it('says "other sessions" in the plural', async () => {
    serve([named('s1', 'Firefox', true), named('s2', 'Chrome'), named('s3', 'Safari')]);
    render(Page);
    expect(await screen.findByRole('button', { name: 'Fermer les 2 autres sessions' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Fermer la session de Safari' })).toBeInTheDocument();
  });
});
