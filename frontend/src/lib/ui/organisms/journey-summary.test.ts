import { render, screen } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import JourneySummary, { type SummaryStep } from './JourneySummary.svelte';

const steps: SummaryStep[] = [
  { id: 'account', title: 'Compte administrateur', state: 'done', stateLabel: 'Fait', href: null },
  { id: 'sources', title: 'Sources', state: 'done', stateLabel: 'Fait', href: '/sources/ajouter' },
  { id: 'readers', title: 'Lecteur', state: 'current', stateLabel: 'En cours', href: '/reglages/destinations/ajouter' },
  { id: 'shelves', title: 'Étagères', state: 'later', stateLabel: 'Plus tard', href: '/reglages/etageres' },
  { id: 'backup', title: 'Sauvegarde', state: 'todo', stateLabel: 'À faire', href: '/reglages/securite' }
];

describe('JourneySummary', () => {
  // req: EF-UX-001
  it('is a table of contents: every step in its order, its state in a word, the count at its foot', () => {
    render(JourneySummary, {
      steps,
      title: 'Sommaire',
      folio: 'carnet de mise en route',
      count: '2 étapes réglées sur 5, 1 remise à plus tard',
      foot: 'Rien n’est obligatoire sauf le compte.',
      barTitle: 'Mise en route',
      barSub: '2 étapes réglées sur 5, 1 remise à plus tard',
      navLabel: 'Sommaire de la mise en route'
    });
    const nav = screen.getByRole('navigation', { name: 'Sommaire de la mise en route' });
    const rows = nav.querySelectorAll('.summary__list > li');
    expect(rows).toHaveLength(5);
    expect(rows[2]).toHaveClass('is-current');
    expect(nav).toHaveTextContent('Sommaire');
    expect(nav).toHaveTextContent('carnet de mise en route');
    expect(nav).toHaveTextContent('2 étapes réglées sur 5, 1 remise à plus tard');
    expect(nav).toHaveTextContent('Rien n’est obligatoire sauf le compte.');
  });

  // req: EF-UX-001
  it('leads to the screen of every step it has one, and marks the step in hand', () => {
    render(JourneySummary, {
      steps,
      title: 'Sommaire',
      count: '2 sur 5',
      barTitle: 'Mise en route',
      navLabel: 'Sommaire de la mise en route'
    });
    expect(screen.getByRole('link', { name: /Sources/ })).toHaveAttribute('href', '/sources/ajouter');
    expect(screen.getByRole('link', { name: /Lecteur/ })).toHaveAttribute('aria-current', 'step');
    // the account is made where the person already is: its row leads nowhere
    expect(screen.queryByRole('link', { name: /Compte administrateur/ })).toBeNull();
  });

  // req: EF-UX-001
  it('folds on a phone into a banner that says where the person stands, and opens on the table', () => {
    render(JourneySummary, {
      steps,
      title: 'Sommaire',
      count: '2 sur 5',
      barTitle: 'Mise en route',
      barSub: '2 étapes réglées sur 5',
      navLabel: 'Sommaire de la mise en route'
    });
    const banner = document.querySelector('details.summary') as HTMLDetailsElement;
    const bar = banner.querySelector('summary');
    expect(bar).not.toBeNull();
    expect(banner.open).toBe(true); // the table stands open; the bar is hidden on a desk
    expect(bar).toHaveTextContent('Mise en route');
    expect(bar).toHaveTextContent('2 étapes réglées sur 5');
    // the small graduated rule follows the order of the list: done, done, current, later, todo
    const ticks = bar!.querySelectorAll('.ticks i');
    expect(ticks).toHaveLength(5);
    expect(ticks[0]).toHaveClass('is-done');
    expect(ticks[1]).toHaveClass('is-done');
    expect(ticks[2]).toHaveClass('is-current');
    expect(ticks[3]).not.toHaveClass('is-done');
  });
});
