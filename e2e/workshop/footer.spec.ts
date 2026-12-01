import {
  CORE_SCREENS,
  expect,
  expectNoHorizontalScroll,
  signInAs,
  test,
  type Role
} from './fixtures';

// M3 L03: AGPL section 13. The link to the source is on every screen, for the administrator, a
// member and someone who has not signed in (who is sent to the sign-in page of the server, which
// carries the link as well). A child's screens end with her books (r3): she was offered the link on
// the sign-in page, and `/api/v1/about` keeps it.

const WHO: (Role | 'anonymous')[] = ['anonymous', 'admin', 'member'];

for (const who of WHO) {
  for (const path of CORE_SCREENS) {
    // req: ENF-LEG-012
    test(`test_ui_footer_has_source_link ${who} ${path}`, async ({ page, request }) => {
      if (who !== 'anonymous') await signInAs(page, who);
      const { source_url } = await (await request.get('/api/v1/source')).json();
      await page.goto(path);
      const footer = page.locator('footer.colophon');
      await expect(footer).toBeVisible();
      const link = footer.getByRole('link', { name: 'Code source' });
      await expect(link).toBeVisible();
      await expect(link).toHaveAttribute('href', source_url);
    });
  }
}

// req: ENF-LEG-012
test('test_footer_source_link_is_reachable_without_scrolling_sideways_at_360', async ({ page }) => {
  await page.goto('/a-classer');
  const link = page.locator('footer.colophon').getByRole('link', { name: 'Code source' });
  await link.scrollIntoViewIfNeeded();
  await expectNoHorizontalScroll(page);
  await expect(link).toBeInViewport();
});

// req: ENF-LEG-012, EF-USR-006
test('test_child_screens_carry_no_colophon', async ({ page }) => {
  await signInAs(page, 'child');
  for (const path of CORE_SCREENS) {
    await page.goto(path);
    await expect(page.getByRole('main').first()).toBeVisible();
    await expect(page.locator('footer.colophon')).toHaveCount(0);
  }
});
