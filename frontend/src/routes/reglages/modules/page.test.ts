import { render, screen, within } from "@testing-library/svelte";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import {
  afterAll,
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
} from "vitest";
import { client } from "#lib/api/client.gen.ts";
import Page from "./+page.svelte";

const BASE = "http://shelfhold.test";
const server = setupServer();
const REPO_URL = "https://index.example.org/plugins";
// the distribution name is not the plugin key: the lifecycle and the attestations speak the key
const PLUGIN = "shelfhold-plugin-exemple";
const KEY = "exemple";

const stale = () =>
  HttpResponse.json(
    {
      type: "/api/v1/problems/reauth-required",
      title: "x",
      status: 401,
      code: "reauth_required",
      auth_age_s: 2000,
      max_age_s: 900,
      reauth_methods: ["password"],
    },
    { status: 401 },
  );
const forbidden = () =>
  HttpResponse.json(
    {
      type: "/api/v1/problems/forbidden",
      title: "x",
      status: 403,
      code: "forbidden",
    },
    { status: 403 },
  );

beforeAll(() => {
  server.listen({ onUnhandledRequest: "error" } as never);
  client.setConfig({ baseUrl: BASE });
});
beforeEach(() => {
  document.cookie = "csrf=tok123";
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe("Écran des modules", () => {
  // req: EF-SRC-017
  it("lists the indexes with their url, fingerprint, version and expiry", async () => {
    server.use(
      http.get(`${BASE}/api/v1/plugin-repos`, () =>
        HttpResponse.json({
          items: [
            {
              url: REPO_URL,
              key_id: "key-1",
              last_version: 7,
              expires: "2026-12-01T00:00:00Z",
              added_at: "2026-11-01T00:00:00Z",
            },
          ],
        }),
      ),
      http.get(`${BASE}/api/v1/plugins`, () =>
        HttpResponse.json({ items: [] }),
      ),
    );
    render(Page);
    expect(
      await screen.findByRole("heading", { name: "Modules", level: 1 }),
    ).toBeTruthy();
    // the card of the index (its address is also a choice of the install form)
    expect((await screen.findAllByText(REPO_URL)).some((el) => el.closest("li"))).toBe(true);
    expect(await screen.findByText(/key-1/)).toBeTruthy();
  });

  // req: EF-SRC-017
  it("adds an index from its url and signer key", async () => {
    server.use(
      http.get(`${BASE}/api/v1/plugin-repos`, () =>
        HttpResponse.json({ items: [] }),
      ),
      http.get(`${BASE}/api/v1/plugins`, () =>
        HttpResponse.json({ items: [] }),
      ),
      http.post(`${BASE}/api/v1/plugin-repos`, () =>
        HttpResponse.json(
          {
            url: REPO_URL,
            key_id: "key-1",
            last_version: 0,
            expires: null,
            added_at: "2026-11-01T00:00:00Z",
          },
          { status: 201 },
        ),
      ),
    );
    render(Page);
    await screen.findByRole("heading", { name: "Modules", level: 1 });
    const urlInput = await screen.findByLabelText(/URL de l.index/);
    await userEvent.type(urlInput, REPO_URL);
    const keyInput = await screen.findByLabelText("Clé publique du signataire");
    await userEvent.type(keyInput, "PUBKEY");
    await userEvent.click(
      screen.getByRole("button", { name: /Ajouter l.index/ }),
    );
    expect((await screen.findAllByText(REPO_URL)).length).toBeGreaterThan(0);
  });

  // req: EF-SRC-017
  it("shows a 403 as a refusal", async () => {
    server.use(
      http.get(`${BASE}/api/v1/plugin-repos`, () => forbidden()),
      http.get(`${BASE}/api/v1/plugins`, () =>
        HttpResponse.json({ items: [] }),
      ),
    );
    render(Page);
    expect((await screen.findAllByRole("alert")).length).toBeGreaterThan(0);
  });

  // req: EF-SRC-017
  it("opens the re-authentication prompt on a reserved action and never simulates it client side", async () => {
    server.use(
      http.get(`${BASE}/api/v1/plugin-repos`, () =>
        HttpResponse.json({ items: [] }),
      ),
      http.get(`${BASE}/api/v1/plugins`, () =>
        HttpResponse.json({
          items: [
            {
              name: PLUGIN,
              key: KEY,
              version: "1.0.0",
              mode: "isolated",
              status: "disabled",
            },
          ],
        }),
      ),
      http.get(`${BASE}/api/v1/plugins/${KEY}/attestations`, () =>
        HttpResponse.json({ items: [] }),
      ),
      http.post(`${BASE}/api/v1/plugins/${PLUGIN}/enabled`, () => stale()),
    );
    render(Page);
    const enable = await screen.findByRole("button", { name: "Activer" });
    await userEvent.click(enable);
    expect(
      await screen.findByRole("region", { name: "Confirmez votre identité" }),
    ).toBeTruthy();
  });

  // req: EF-SRC-017
  it("attests a value for a module", async () => {
    let posted: Record<string, unknown> | null = null;
    server.use(
      http.get(`${BASE}/api/v1/plugin-repos`, () =>
        HttpResponse.json({ items: [] }),
      ),
      http.get(`${BASE}/api/v1/plugins`, () =>
        HttpResponse.json({
          items: [
            {
              name: PLUGIN,
              key: KEY,
              version: "1.0.0",
              mode: "isolated",
              status: "enabled",
            },
          ],
        }),
      ),
      http.get(`${BASE}/api/v1/plugins/${KEY}/attestations`, () =>
        HttpResponse.json({
          items: posted
            ? [
                {
                  plugin_key: KEY,
                  field: "content_trust",
                  value: "publisher",
                  plugin_version: "1.0.0",
                  attested_at: "2026-11-01T00:00:00Z",
                },
              ]
            : [],
        }),
      ),
      http.post(
        `${BASE}/api/v1/plugins/${KEY}/attestations`,
        async ({ request }) => {
          posted = (await request.json()) as Record<string, unknown>;
          return HttpResponse.json({
            plugin_key: KEY,
            field: "content_trust",
            value: "publisher",
            plugin_version: "1.0.0",
            attested_at: "2026-11-01T00:00:00Z",
          });
        },
      ),
    );
    render(Page);
    await screen.findByRole("heading", { name: "Modules", level: 1 });
    // the module is chosen among the installed ones, never typed
    expect((await screen.findByLabelText("Module") as HTMLSelectElement).value).toBe(KEY);
    await userEvent.click(screen.getByRole("button", { name: "Attester" }));
    expect(posted).toMatchObject({
      field: "content_trust",
      value: "publisher",
    });
    expect(await screen.findByText(/content_trust: publisher/)).toBeTruthy();
  });

  // req: EF-UX-011
  it("shows the trust card with three lines", async () => {
    server.use(
      http.get(`${BASE}/api/v1/plugin-repos`, () =>
        HttpResponse.json({ items: [] }),
      ),
      http.get(`${BASE}/api/v1/plugins`, () =>
        HttpResponse.json({
          items: [
            {
              name: PLUGIN,
              key: KEY,
              version: "1.0.0",
              mode: "isolated",
              status: "enabled",
            },
          ],
        }),
      ),
      http.get(`${BASE}/api/v1/plugins/${KEY}/attestations`, () =>
        HttpResponse.json({
          items: [
            {
              plugin_key: KEY,
              field: "content_trust",
              value: "publisher",
              plugin_version: "1.0.0",
              attested_at: "2026-11-01T00:00:00Z",
            },
          ],
        }),
      ),
    );
    render(Page);
    const list = await screen.findByRole("list", {
      name: "Niveau de confiance",
    });
    expect(within(list).getAllByRole("listitem")).toHaveLength(3);
  });

  // req: EF-SRC-020
  it("updates, pins and rolls back a module", async () => {
    let pinned = false;
    let unpinned = false;
    server.use(
      http.get(`${BASE}/api/v1/plugin-repos`, () =>
        HttpResponse.json({ items: [] }),
      ),
      http.get(`${BASE}/api/v1/plugins`, () =>
        HttpResponse.json({
          items: [
            {
              name: PLUGIN,
              key: KEY,
              version: "1.0.0",
              mode: "isolated",
              status: "enabled",
            },
          ],
        }),
      ),
      http.get(`${BASE}/api/v1/plugins/${KEY}/attestations`, () =>
        HttpResponse.json({ items: [] }),
      ),
      http.post(`${BASE}/api/v1/plugins/${KEY}/update`, () =>
        HttpResponse.json({
          name: PLUGIN,
          key: KEY,
          version: "1.1.0",
          mode: "isolated",
          status: "enabled",
        }),
      ),
      http.post(`${BASE}/api/v1/plugins/${KEY}/pin`, () => {
        pinned = true;
        return HttpResponse.json({
          name: PLUGIN,
          key: KEY,
          version: "1.1.0",
          mode: "isolated",
          status: "enabled",
        });
      }),
      http.delete(`${BASE}/api/v1/plugins/${KEY}/pin`, () => {
        unpinned = true;
        return HttpResponse.json({
          name: PLUGIN,
          key: KEY,
          version: "1.1.0",
          mode: "isolated",
          status: "enabled",
        });
      }),
      http.post(`${BASE}/api/v1/plugins/${KEY}/rollback`, () => stale()),
    );
    render(Page);
    await userEvent.click(
      await screen.findByRole("button", { name: "Mettre à jour" }),
    );
    expect(await screen.findByText("1.1.0")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Épingler" }));
    expect(pinned).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Désépingler" }));
    expect(unpinned).toBe(true);
    await userEvent.click(
      screen.getByRole("button", { name: "Retour arrière" }),
    );
    await userEvent.click(
      await screen.findByRole("button", { name: "Revenir en arrière" }),
    );
    expect(
      await screen.findByRole("region", { name: "Confirmez votre identité" }),
    ).toBeTruthy();
  });

  // req: EF-SRC-017, EF-UX-011
  it("explains what a module and an index are, and says what to do when there is none", async () => {
    server.use(
      http.get(`${BASE}/api/v1/plugin-repos`, () => HttpResponse.json({ items: [] })),
      http.get(`${BASE}/api/v1/plugins`, () => HttpResponse.json({ items: [] })),
    );
    render(Page);
    const intro = await screen.findByTestId("modules-intro");
    expect(intro.textContent).toMatch(/extension facultative/);
    expect(intro.textContent).toMatch(/index/);
    expect(within(intro).getByRole("link", { name: /sources/ }).getAttribute("href")).toBe("/sources");
    expect(await screen.findByText(/ajoutez d.abord un index/)).toBeTruthy();
    // no form to install from an index that does not exist, nor to attest a module that is not there
    expect(screen.queryByText("Installer depuis un index")).toBeNull();
    expect(screen.queryByText("Attester un module")).toBeNull();
    const add = screen.getAllByRole("button", { name: "Ajouter un index" })[0]!;
    await userEvent.click(add);
    expect((screen.getByText("Ajouter un index", { selector: "summary" }).closest("details") as HTMLDetailsElement).open).toBe(true);
  });

  // req: EF-SRC-017
  it("installs a module from a pinned index, then uninstalls it after a confirmation", { timeout: 30000 }, async () => {
    let installed: Record<string, unknown> | null = null;
    let removed = false;
    const plugin = { name: PLUGIN, key: KEY, version: "1.0.0", mode: "isolated", status: "disabled" };
    server.use(
      http.get(`${BASE}/api/v1/plugin-repos`, () =>
        HttpResponse.json({
          items: [{ url: REPO_URL, key_id: "key-1", last_version: 3, expires: null, added_at: "2026-11-01T00:00:00Z" }],
        }),
      ),
      http.get(`${BASE}/api/v1/plugins`, () => HttpResponse.json({ items: [] })),
      http.get(`${BASE}/api/v1/plugins/${KEY}/attestations`, () => HttpResponse.json({ items: [] })),
      http.post(`${BASE}/api/v1/plugins/install`, async ({ request }) => {
        installed = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ plugin, held: null, deprecated: false, replaced_by: null }, { status: 201 });
      }),
      http.delete(`${BASE}/api/v1/plugins/${PLUGIN}`, () => {
        removed = true;
        return HttpResponse.json({ removed: PLUGIN, orphaned: 0 });
      }),
    );
    render(Page);
    expect(await screen.findByText(/choisissez-le dans un de vos index/)).toBeTruthy();
    await userEvent.type(await screen.findByLabelText(/Nom du module/), KEY);
    await userEvent.click(screen.getByRole("button", { name: "Installer" }));
    expect(installed).toEqual({ index_url: REPO_URL, key: KEY });
    expect(await screen.findByText(/Module installé/)).toBeTruthy();
    await userEvent.click(await screen.findByRole("button", { name: "Désinstaller" }));
    await userEvent.click(await screen.findByRole("button", { name: "Désinstaller le module" }));
    expect(await screen.findByText("Module désinstallé.")).toBeTruthy();
    expect(removed).toBe(true);
  });

  // req: EF-SRC-017
  it("asks for the password again before installing", { timeout: 30000 }, async () => {
    let calls = 0;
    server.use(
      http.get(`${BASE}/api/v1/plugin-repos`, () =>
        HttpResponse.json({
          items: [{ url: REPO_URL, key_id: "key-1", last_version: 3, expires: null, added_at: "2026-11-01T00:00:00Z" }],
        }),
      ),
      http.get(`${BASE}/api/v1/plugins`, () => HttpResponse.json({ items: [] })),
      http.post(`${BASE}/api/v1/plugins/install`, () => {
        calls += 1;
        return calls === 1
          ? stale()
          : HttpResponse.json(
              { type: "/api/v1/problems/plugin-install-refused", title: "x", status: 422, code: "plugin.install_refused" },
              { status: 422 },
            );
      }),
    );
    render(Page);
    await userEvent.type(await screen.findByLabelText(/Nom du module/), KEY);
    await userEvent.click(screen.getByRole("button", { name: "Installer" }));
    expect(await screen.findByRole("region", { name: "Confirmez votre identité" })).toBeTruthy();
    expect(calls).toBe(1);
  });
});
