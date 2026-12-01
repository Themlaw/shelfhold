import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { beforeEach, describe, expect, it } from 'vitest';
import { bootScript } from '../../../scripts/csp.ts';
import {
  COLOR_SCHEMES,
  DEFAULT_THEME,
  STORAGE_KEY,
  THEMES,
  applyAppearance,
  loadAppearance,
  rememberAppearance
} from './index.ts';
import { VARIANT_POINTS, variantProperty } from './variants.ts';

const here = dirname(fileURLToPath(import.meta.url));
const appHtml = readFileSync(join(here, '..', '..', 'app.html'), 'utf8');

/** Run the boot script of `app.html` the way the browser does: once, before anything renders. */
function boot(stored: string | null) {
  document.documentElement.setAttribute('data-theme', DEFAULT_THEME); // the markup of app.html
  document.documentElement.removeAttribute('data-color-scheme');
  if (stored !== null) localStorage.setItem(STORAGE_KEY, stored);
  else localStorage.removeItem(STORAGE_KEY);
  new Function(bootScript(appHtml))();
  const root = document.documentElement;
  return { theme: root.getAttribute('data-theme'), scheme: root.getAttribute('data-color-scheme') };
}

describe('theme mechanism', () => {
  beforeEach(() => localStorage.clear());

  // req: EF-UX-012
  it('ships themes A, B, C and D, A being the default', () => {
    expect(THEMES).toEqual(['bibliotheque', 'console', 'galerie', 'calme']);
    expect(DEFAULT_THEME).toBe('bibliotheque');
    expect(COLOR_SCHEMES).toEqual(['auto', 'light', 'dark']);
    const dirs = readdirSync(join(here), { withFileTypes: true }).filter((e) => e.isDirectory());
    expect(dirs.map((e) => e.name).sort()).toEqual([...THEMES].sort());
  });

  // req: EF-UX-012
  it('the boot script sets the attributes from the remembered appearance, before any render', () => {
    expect(document.body.children.length).toBe(0);
    const stored = JSON.stringify({ theme: 'bibliotheque', colorScheme: 'dark' });
    expect(boot(stored)).toEqual({ theme: 'bibliotheque', scheme: 'dark' });
    expect(boot(JSON.stringify({ theme: 'bibliotheque', colorScheme: 'light' }))).toEqual({
      theme: 'bibliotheque',
      scheme: 'light'
    });
  });

  // req: EF-UX-012
  it('the boot script leaves the system scheme alone for "auto" or nothing stored', () => {
    expect(boot(null).scheme).toBeNull();
    expect(boot(JSON.stringify({ theme: 'bibliotheque', colorScheme: 'auto' })).scheme).toBeNull();
  });

  // req: EF-UX-012, ENF-SEC-004
  it.each([
    '{"theme":"<script>alert(1)</script>","colorScheme":"dark"}',
    '{"theme":"nope","colorScheme":"neon"}',
    '{"theme":"bibliotheque\\" onload=\\"x","colorScheme":"dark\\"]{}"}',
    '{"theme":{"toString":1},"colorScheme":["dark"]}',
    '{"theme":"__proto__","colorScheme":"constructor"}',
    'not json',
    '"dark"',
    'null',
    ''
  ])('the boot script ignores a tampered storage value: %s', (stored) => {
    const root = boot(stored);
    expect(root.theme).toBe('bibliotheque'); // the markup default, never what was stored
    expect(['dark', 'light', null]).toContain(root.scheme);
    expect(document.documentElement.outerHTML).not.toContain('<script>alert');
  });

  // req: EF-UX-012
  it('the boot script does not throw when the storage is unavailable', () => {
    const real = Object.getOwnPropertyDescriptor(window, 'localStorage')!;
    Object.defineProperty(window, 'localStorage', {
      configurable: true,
      get() {
        throw new Error('blocked');
      }
    });
    try {
      expect(() => new Function(bootScript(appHtml))()).not.toThrow();
    } finally {
      Object.defineProperty(window, 'localStorage', real);
    }
  });

  // req: EF-UX-012
  it('the markup default and the boot script agree with the list of themes', () => {
    expect(appHtml).toMatch(new RegExp(`<html[^>]*data-theme="${DEFAULT_THEME}"`));
    for (const theme of THEMES) expect(bootScript(appHtml)).toContain(`'${theme}'`);
  });

  // req: EF-UX-012
  it('applies and remembers an appearance, and refuses what is not on the list', () => {
    const root = document.documentElement;
    applyAppearance(root, { theme: 'bibliotheque', colorScheme: 'dark' });
    expect(root.dataset.colorScheme).toBe('dark');
    rememberAppearance(localStorage, { theme: 'bibliotheque', colorScheme: 'dark' });
    expect(loadAppearance(localStorage)).toEqual({ theme: 'bibliotheque', colorScheme: 'dark' });
    applyAppearance(root, { theme: 'bibliotheque', colorScheme: 'auto' });
    expect(root.hasAttribute('data-color-scheme')).toBe(false);
    applyAppearance(root, { theme: 'x"y' as never, colorScheme: 'neon' as never });
    expect(root.dataset.theme).toBe('bibliotheque');
    expect(root.hasAttribute('data-color-scheme')).toBe(false);
    localStorage.setItem(STORAGE_KEY, '{"theme":"nope"}');
    expect(loadAppearance(localStorage)).toEqual({ theme: DEFAULT_THEME, colorScheme: 'auto' });
  });
});

describe('theme B "Console"', () => {
  // req: EF-UX-012
  it('is applied and remembered like any theme, and the boot script knows it', () => {
    const root = document.documentElement;
    applyAppearance(root, { theme: 'console', colorScheme: 'dark' });
    expect(root.dataset.theme).toBe('console');
    rememberAppearance(localStorage, { theme: 'console', colorScheme: 'light' });
    expect(loadAppearance(localStorage)).toEqual({ theme: 'console', colorScheme: 'light' });
    expect(boot(JSON.stringify({ theme: 'console', colorScheme: 'dark' }))).toEqual({
      theme: 'console',
      scheme: 'dark'
    });
  });

  // req: EF-UX-012
  it('compiles to its own block, in light and in dark, with its list layout', () => {
    const css = readFileSync(join(here, 'themes.css'), 'utf8');
    const block = css.match(/:root\[data-theme="console"\] \{[^}]*\}/s)?.[0] ?? '';
    expect(block).toContain('--color-accent:');
    expect(block).toContain('--variant-cover-layout: list;');
    expect(css).toMatch(/:root\[data-theme="console"\]\[data-color-scheme="dark"\] \{/);
    expect(css).toMatch(/\(prefers-color-scheme: dark\)[^@]*:root\[data-theme="console"\]:not/s);
  });

  // req: EF-UX-012
  it('every theme folder is on the list, and the list holds nothing else', () => {
    const dirs = readdirSync(here, { withFileTypes: true }).filter((e) => e.isDirectory());
    expect(dirs.map((e) => e.name).sort()).toEqual([...THEMES].sort());
  });
});

describe('variants of Papier et encre', () => {
  const read = (name: string) =>
    JSON.parse(readFileSync(join(here, name, 'tokens.json'), 'utf8')) as {
      light: { color: Record<string, { $value: string }> };
      dark: { color: Record<string, { $value: string }> };
      shared: { font: unknown; radius: unknown };
    };

  // req: EF-UX-012
  it.each(['console', 'galerie', 'calme'])('%s has the type and the covers of the default theme', (name) => {
    const base = read('bibliotheque');
    const variant = read(name);
    expect(variant.shared.font).toEqual(base.shared.font);
    expect(variant.shared.radius).toEqual(base.shared.radius);
  });

  // req: EF-UX-012
  it.each(['console', 'galerie', 'calme'])('%s keeps no violet or bright orange accent', (name) => {
    const variant = read(name);
    for (const scheme of [variant.light, variant.dark]) {
      expect(scheme.color['accent']!.$value).not.toMatch(/^#(6D28D9|A78BFA|D93400|FF7A45)$/i);
    }
  });
});

describe('theme variants', () => {
  // req: EF-UX-012
  it('is a closed list of the points a component reads, as CSS properties', () => {
    expect(Object.keys(VARIANT_POINTS)).toEqual(['cover_layout']);
    expect(variantProperty('cover_layout')).toBe('--variant-cover-layout');
  });

  // req: EF-UX-012
  it('every theme declares each point with a value of the list, and nothing else', () => {
    const themes = readdirSync(here, { withFileTypes: true }).filter((e) => e.isDirectory());
    for (const theme of themes) {
      const tokens = JSON.parse(readFileSync(join(here, theme.name, 'tokens.json'), 'utf8'));
      const declared = tokens.shared.variant as Record<string, { $value: string }>;
      expect(Object.keys(declared).sort(), theme.name).toEqual(
        Object.keys(VARIANT_POINTS).map((k) => k.replace('_', '-')).sort()
      );
      for (const [point, values] of Object.entries(VARIANT_POINTS)) {
        expect(values as readonly string[], `${theme.name}/${point}`).toContain(
          declared[point.replace('_', '-')]!.$value
        );
      }
    }
  });

  // req: EF-UX-012
  it('compiles the variants to custom properties under the theme', () => {
    const css = readFileSync(join(here, 'themes.css'), 'utf8');
    expect(css).toMatch(/:root\[data-theme="bibliotheque"\] \{[^}]*--variant-cover-layout:/s);
    expect(css).not.toContain('--variant-nav-width:');
  });
});

describe('sticky masthead', () => {
  // req: EF-UX-012
  it('keeps what is scrolled to out from under the masthead', () => {
    const css = readFileSync(join(here, '..', '..', 'routes', 'global.css'), 'utf8');
    expect(css).toMatch(/html\s*{\s*scroll-padding-block-start:\s*calc\(var\(--header-h\)/);
    const header = readFileSync(join(here, '..', 'ui', 'organisms', 'AppHeader.svelte'), 'utf8');
    expect(header).toMatch(/position:\s*sticky;[^}]*top:\s*0/s);
  });
});
