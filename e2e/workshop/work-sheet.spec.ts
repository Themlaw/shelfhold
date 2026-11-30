import {
  expect,
  expectNoHorizontalScroll,
  expectScreenAccessible,
  signInAs,
  test
} from './fixtures';

// The sheet of a book for every profile (EF-USR-015): the workshop database holds no readable
// file, so the server's answer is stubbed at the network to judge both states, a book that can be
// read and one that cannot yet.

const WORK = '01HZZZZZZZZZZZZZZZZZZZZZZW';
const UNIT = '01HZZZZZZZZZZZZZZZZZZZZZZU';
const sheet = (over: Record<string, unknown> = {}) => ({
  work_id: WORK,
  title: 'Les Fables',
  kind: 'book',
  authors: ['Jean de La Fontaine'],
  summary: 'Un recueil de fables en vers.',
  cover_hash: null,
  edition_id: null,
  read_unit_id: UNIT,
  ...over
});

for (const role of ['admin', 'member', 'child'] as const) {
  // req: EF-USR-015, ENF-A11Y-001
  test(`test_work_sheet_unreadable_${role}`, async ({ page }) => {
    await signInAs(page, role);
    await page.route(`**/api/v1/works/${WORK}`, (route) => route.fulfill({ json: sheet({ read_unit_id: null }) }));
    await page.goto(`/oeuvre/${WORK}`);
    await page.getByRole('heading', { level: 1, name: 'Les Fables' }).waitFor();
    const sentence =
      role === 'child' ? 'Ce livre n’est pas encore prêt. Demande à un parent.' : 'Ce livre n’a pas encore de fichier que Shelfhold sait lire.';
    await expect(page.getByText(sentence)).toBeVisible();
    await expect(page.getByRole('link', { name: 'Lire' })).toHaveCount(0);
    await expectScreenAccessible(page);
    for (const size of [{ width: 1280, height: 800 }, { width: 390, height: 780 }]) {
      await page.setViewportSize(size);
      await expectNoHorizontalScroll(page);
    }
  });
}

// req: EF-USR-015, ENF-A11Y-001
test('test_work_sheet_readable', async ({ page }) => {
  await signInAs(page, 'member');
  await page.route(`**/api/v1/works/${WORK}`, (route) => route.fulfill({ json: sheet() }));
  await page.route('**/api/reader/unit/*/publication*', (route) =>
    route.fulfill({
      json: {
        carrier_id: 'C1', carrier_type: 'content', expires_at: '2099-01-01T00:00:00Z', kind: 'pages', language: 'fr',
        number: '1', package: null, pages: [{ index: 0, href: '/content/T/p1.jpg', media_type: 'image/jpeg' }],
        reading_direction: 'ltr', scope: 'full', spine: [], title: 'Les Fables'
      }
    })
  );
  await page.goto(`/oeuvre/${WORK}`);
  const read = page.getByRole('link', { name: 'Lire' });
  await expect(read).toHaveAttribute('href', `/lire/unit/${UNIT}?from=${WORK}`);
  const box = await read.boundingBox();
  expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
  await expectScreenAccessible(page);
});

// req: EF-USR-015
test('test_library_cards_all_lead_to_a_sheet', async ({ page }) => {
  for (const role of ['admin', 'member', 'child'] as const) {
    await signInAs(page, role);
    await page.goto('/bibliotheque');
    await page.locator('a[href^="/oeuvre/"]').first().waitFor(); // the covers come after the page
    const cards = page.getByRole('heading', { level: 2 });
    const count = await cards.count();
    expect(count).toBeGreaterThan(0);
    const sheets = await page.locator('a[href^="/oeuvre/"]').count();
    expect(sheets, `${role}: no inert card`).toBe(count);
  }
});
