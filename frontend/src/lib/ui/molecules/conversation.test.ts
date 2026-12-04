import { render, screen, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import Ask from './Ask.svelte';
import Say from './Say.svelte';
import StepRule from './StepRule.svelte';
import TechDetails from './TechDetails.svelte';
import Trail from './Trail.svelte';

describe('Ask', () => {
  // req: EF-UX-001
  it('asks its question in a heading, with the reason under it', () => {
    render(Ask, { title: 'Quel est le code d’installation ?', why: 'Il prouve que c’est vous.' });
    const heading = screen.getByRole('heading', { level: 1, name: 'Quel est le code d’installation ?' });
    expect(heading).toHaveAttribute('tabindex', '-1');
    expect(screen.getByText('Il prouve que c’est vous.')).toBeInTheDocument();
  });

  // req: EF-UX-001
  it('can stand at the second level, without a reason', () => {
    render(Ask, { title: 'D’où viendront vos livres ?', level: 2 });
    expect(screen.getByRole('heading', { level: 2, name: 'D’où viendront vos livres ?' })).toBeInTheDocument();
  });
});

describe('StepRule', () => {
  // req: EF-UX-001
  it('says where the person stands, and draws one segment per question in their order', () => {
    render(StepRule, { line: 'Question 2 sur 3', name: 'Votre compte', total: 3, done: 1 });
    expect(screen.getByText('Question 2 sur 3')).toBeInTheDocument();
    expect(screen.getByText('Votre compte')).toBeInTheDocument();
    const ticks = document.querySelectorAll('.ticks li');
    expect(ticks).toHaveLength(3);
    expect(ticks[0]).toHaveClass('is-done');
    expect(ticks[1]).toHaveAttribute('aria-current', 'step');
    expect(ticks[2]).not.toHaveClass('is-done');
  });
});

describe('Trail', () => {
  const items = [
    { id: 'token', label: 'Code d’installation', value: 'Reçu', ok: true },
    { id: 'username', label: 'Identifiant', value: 'claire' }
  ];

  // req: EF-UX-001
  it('keeps the answers above, each one « Modifier » away from its question', async () => {
    const onedit = vi.fn();
    render(Trail, {
      items,
      listLabel: 'Vos réponses jusqu’ici',
      foldLabel: 'Vos réponses (2)',
      editLabel: 'Modifier',
      onedit
    });
    const wide = screen.getAllByRole('list', { name: 'Vos réponses jusqu’ici' });
    expect(wide).toHaveLength(2); // the wide one, and the one folded for a phone
    const user = userEvent.setup();
    const edit = within(wide[0]!).getAllByRole('button', { name: /Modifier/ });
    expect(edit).toHaveLength(2);
    await user.click(edit[1]!);
    expect(onedit).toHaveBeenCalledWith('username');
  });

  // req: EF-UX-001
  it('folds on a phone under « Vos réponses (2) », with the last answer in the summary', () => {
    render(Trail, {
      items,
      listLabel: 'Vos réponses jusqu’ici',
      foldLabel: 'Vos réponses (2)',
      editLabel: 'Modifier',
      onedit: () => {}
    });
    const fold = document.querySelector('details.trail-fold') as HTMLDetailsElement;
    expect(fold).not.toBeNull();
    expect(fold.open).toBe(false);
    const summary = fold.querySelector('summary');
    expect(summary).not.toBeNull();
    expect(summary).toHaveTextContent('Vos réponses (2)');
    expect(summary).toHaveTextContent('claire');
  });
});

describe('Say', () => {
  // req: EF-UX-001
  it('an error is announced, glued under its field, with the details folded at the end', async () => {
    render(Say, {
      what: 'Ce code n’est pas le bon.',
      how: 'Prenez la ligne la plus récente des journaux.',
      field: true,
      details: [
        { label: 'Code', value: 'setup_token_invalid' },
        { label: 'Erreur', value: '403' }
      ]
    });
    const say = screen.getByRole('alert');
    expect(say).toHaveTextContent('Ce code n’est pas le bon.');
    expect(say).toHaveTextContent('Prenez la ligne la plus récente des journaux.');
    const details = say.querySelector('details');
    expect(details?.open).toBe(false); // folded until asked for
    const user = userEvent.setup();
    await user.click(screen.getByText('Détails techniques'));
    expect(details?.open).toBe(true);
    expect(screen.getByText('setup_token_invalid')).toBeInTheDocument();
    expect(screen.getByText('403')).toBeInTheDocument();
  });

  // req: EF-UX-001
  it('a warning or a success is a status, not an alarm', () => {
    const { unmount } = render(Say, { tone: 'warning', what: 'Rien ne peut être créé.', live: 'polite' });
    expect(screen.getByRole('status')).toHaveTextContent('Rien ne peut être créé.');
    unmount();
    render(Say, { tone: 'success', what: 'Connectée.', live: 'polite' });
    expect(screen.getByRole('status')).toHaveTextContent('Connectée.');
  });
});

describe('TechDetails', () => {
  // req: EF-UX-001
  it('folds the stable codes behind a chevron, in mono, label against value', async () => {
    render(TechDetails, {
      rows: [
        { label: 'Code', value: 'kavita.auth_rejected' },
        { label: 'Erreur', value: '401' }
      ]
    });
    const details = document.querySelector('details.tech') as HTMLDetailsElement;
    expect(details.open).toBe(false);
    const user = userEvent.setup();
    await user.click(screen.getByText('Détails techniques'));
    expect(details.open).toBe(true);
    expect(screen.getByText('kavita.auth_rejected')).toBeInTheDocument();
    expect(screen.getByText('Erreur')).toBeInTheDocument();
    expect(screen.getByText('401')).toBeInTheDocument();
  });
});
