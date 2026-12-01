import { readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { afterEach, describe, expect, it } from 'vitest';
import { screen } from '@testing-library/svelte';
import { hideBoot, showAppIcon, showBoot } from './boot.ts';

afterEach(() => hideBoot());

describe('the screen drawn while the shell opens', () => {
  // req: EF-UX-003
  it('says at once that the library is opening, then gives way', () => {
    showBoot();
    showBoot(); // twice draws it once
    expect(screen.getAllByRole('status')).toHaveLength(1);
    expect(screen.getByRole('status')).toHaveTextContent('Ouverture de la bibliothèque…');
    hideBoot();
    expect(screen.queryByRole('status')).toBeNull();
    expect(screen.queryByRole('banner')).toBeNull();
  });

  // req: EF-UX-003
  it('takes the place of the line app.html draws before any script ran: never a blank page', () => {
    const html = readFileSync(join(process.cwd(), 'src', 'app.html'), 'utf8');
    expect(html).toMatch(/<link rel="stylesheet" href="\/boot\.css" \/>/);
    expect(html).toMatch(/<div id="boot-static" class="boot-static" role="status"/);
    // a visitor not signed in sees this too: no name, no logo before the sign-in page
    const start = html.indexOf('<div id="boot-static"');
    expect(html.slice(start, html.indexOf('</div>', start))).not.toMatch(/Shelfhold|<img|<svg/i);
    expect(statSync(join(process.cwd(), 'static', 'boot.css')).isFile()).toBe(true);
    document.body.insertAdjacentHTML('afterbegin', '<div id="boot-static" role="status"></div>');
    showBoot();
    expect(document.getElementById('boot-static')).toBeNull();
    expect(screen.getAllByRole('status')).toHaveLength(1);
    expect(screen.getByRole('status')).toHaveTextContent('Ouverture de la bibliothèque…');
  });

  // req: ENF-PRIV-002, EF-UX-003
  it('shows a visitor without a session neither the name nor the logo: no masthead, no icon of the tab', () => {
    const html = readFileSync(join(process.cwd(), 'src', 'app.html'), 'utf8');
    expect(html).not.toMatch(/<link rel="icon"/); // the logo of the tab waits for a session
    showBoot();
    expect(document.body.textContent).not.toContain('Shelfhold');
    expect(document.body.textContent).not.toMatch(/bibliothèque de la maison/i);
    expect(screen.queryByRole('banner')).toBeNull();
    expect(document.querySelector('svg, img')).toBeNull();
    expect(document.querySelector('link[rel="icon"]')).toBeNull();
  });

  // req: ENF-PRIV-002
  it('adds the icon of the tab once, when a session is confirmed', () => {
    showAppIcon();
    showAppIcon();
    const icons = document.querySelectorAll('link[rel="icon"]');
    expect(icons).toHaveLength(1);
    expect(icons[0]).toHaveAttribute('href', '/icons/icon.svg');
    icons[0]!.remove();
  });
});
