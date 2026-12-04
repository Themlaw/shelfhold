import { createRawSnippet } from "svelte";
import { render, screen, within } from "@testing-library/svelte";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import AppHeader from "./AppHeader.svelte";
import Colophon from "./Colophon.svelte";
import DataTable from "./DataTable.svelte";
import ErrorScreen, { errorKind } from "./ErrorScreen.svelte";
import MobileTabBar from "./MobileTabBar.svelte";
import PageHead from "./PageHead.svelte";
import SettingsForm from "./SettingsForm.svelte";
import Shelf from "./Shelf.svelte";
import StatBar from "./StatBar.svelte";
import TableOfContents from "./TableOfContents.svelte";

const html = (markup: string) =>
  createRawSnippet(() => ({ render: () => markup }));

describe("AppHeader", () => {
  // req: EF-UX-005
  it("signed in: the house, the search of the catalogue and the account of the person", () => {
    render(AppHeader, { user: { name: "Claire", role: "admin" } });
    expect(screen.getByRole("banner")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Shelfhold/ })).toHaveAttribute(
      "href",
      "/",
    );
    expect(screen.getByRole("search")).toHaveAttribute("action", "/chercher");
    expect(
      screen.getByRole("button", { name: "Compte de Claire Administrateur" }),
    ).toHaveAttribute("aria-haspopup", "menu");
    expect(screen.queryByRole("link", { name: "Se connecter" })).toBeNull();
  });

  // req: EF-UX-005
  it("a child reads « La bibliothèque de » her name", () => {
    render(AppHeader, { user: { name: "Louise", role: "child" } });
    expect(screen.getByText("La bibliothèque de Louise")).toBeInTheDocument();
  });

  // req: EF-UX-005
  it("a child account menu offers the offline copies and none of the account pages", async () => {
    render(AppHeader, { user: { name: "Louise", role: "child" } });
    await userEvent.click(
      screen.getByRole("button", { name: "Compte de Louise Enfant" }),
    );
    const items = await vi.waitFor(() => {
      const found = screen.queryAllByRole("menuitem", { hidden: true });
      if (found.length < 2) throw new Error("menu closed");
      return found;
    });
    const labels = items.map((item) => item.textContent?.trim());
    expect(labels).toContain("Livres sans réseau");
    expect(labels).not.toContain("Copies hors ligne");
    expect(labels).not.toContain("Clés d’accès");
    expect(labels).not.toContain("Suivi de lecture");
  });

  // req: EF-UX-005
  it("a member account menu offers the trackers but not the passkeys, which are the admin's", async () => {
    render(AppHeader, { user: { name: "Antoine", role: "adult" } });
    await userEvent.click(
      screen.getByRole("button", { name: "Compte de Antoine Adulte" }),
    );
    const items = await vi.waitFor(() => {
      const found = screen.queryAllByRole("menuitem", { hidden: true });
      if (found.length < 2) throw new Error("menu closed");
      return found;
    });
    const labels = items.map((item) => item.textContent?.trim());
    expect(labels).toContain("Suivi de lecture");
    expect(labels).not.toContain("Clés d’accès");
  });

  // req: EF-UX-005
  it("hides the sign-in link while the instance needs an admin account", () => {
    render(AppHeader, { user: null, needsAdmin: true });
    expect(screen.queryByRole("link", { name: "Se connecter" })).toBeNull();
  });

  // req: EF-UX-001
  it("names the house only once someone is signed in: a new instance shows neither the name nor the mark", () => {
    const { container, unmount } = render(AppHeader, { user: null, needsAdmin: true });
    expect(screen.queryByText("Shelfhold")).toBeNull();
    expect(container.querySelector(".brand__mark")).toBeNull();
    expect(screen.getByTestId("neutral-brand")).toBeInTheDocument();
    unmount();
    render(AppHeader, { user: { name: "Claire", role: "admin" }, needsAdmin: true });
    expect(screen.getByText("Shelfhold")).toBeInTheDocument();
  });

  // req: EF-UX-012
  it("the scheme button opens a menu of three choices, the current one checked", async () => {
    render(AppHeader, { user: null, scheme: "dark" });
    const button = screen.getByRole("button", { name: /Apparence/ });
    expect(button.querySelector('[data-icon="moon"]')).not.toBeNull();
    await userEvent.click(button);
    const items = await vi.waitFor(() => {
      const found = screen.queryAllByRole("menuitemradio", { hidden: true });
      if (found.length !== 3) throw new Error("menu closed");
      return found;
    });
    expect(
      items.map((i) => [i.textContent?.trim(), i.getAttribute("aria-checked")]),
    ).toEqual([
      ["Clair", "false"],
      ["Sombre", "true"],
      ["Comme le système", "false"],
    ]);
  });

  // req: EF-UX-012
  it("the button of « as the system » draws neither a document nor a sun: its icon is its own", () => {
    render(AppHeader, { user: null, scheme: "auto" });
    const button = screen.getByRole("button", { name: /Apparence/ });
    expect(button.querySelector('[data-icon="contrast"]')).not.toBeNull();
    expect(button.querySelector('[data-icon="device"]')).toBeNull();
  });

  // req: EF-UX-012
  it("the scheme menu opens with the focus on the ticked choice, not on the first", async () => {
    render(AppHeader, { user: null, scheme: "dark" });
    screen.getByRole("button", { name: /Apparence/ }).focus();
    await userEvent.keyboard("{Enter}");
    await vi.waitFor(() => {
      const active = document.activeElement;
      expect(active?.getAttribute("role")).toBe("menuitemradio");
      expect(active?.textContent?.trim()).toBe("Sombre");
    });
  });
});

describe("TableOfContents and MobileTabBar", () => {
  const groups = [
    {
      label: "Lire",
      entries: [
        { href: "/", label: "Accueil", icon: "home" as const },
        {
          href: "/mes-demandes",
          label: "Mes demandes",
          icon: "inbox" as const,
          folio: 3,
          alert: true,
        },
      ],
    },
  ];

  // req: EF-UX-005
  it("marks the current entry, and says a folio waits for an action in words", () => {
    render(TableOfContents, {
      groups,
      current: "/mes-demandes",
      label: "Navigation principale",
      title: "Table des matières",
    });
    const nav = screen.getByRole("navigation", {
      name: "Navigation principale",
    });
    const current = within(nav).getByRole("link", { name: /Mes demandes/ });
    expect(current).toHaveAttribute("aria-current", "page");
    expect(current).toHaveTextContent("3 à traiter");
    expect(
      within(nav).getByRole("link", { name: "Accueil" }),
    ).not.toHaveAttribute("aria-current");
  });

  // req: ENF-A11Y-004
  it("the tab bar marks its current tab and opens the rest with « Plus »", async () => {
    const onmore = vi.fn();
    render(MobileTabBar, {
      entries: groups[0]!.entries,
      current: "/",
      label: "Navigation mobile",
      onmore,
    });
    const bar = screen.getByRole("navigation", { name: "Navigation mobile" });
    expect(within(bar).getByRole("link", { name: "Accueil" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    const more = within(bar).getByRole("button", { name: "Plus" });
    expect(more).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(more);
    expect(onmore).toHaveBeenCalled();
  });

  // req: ENF-A11Y-004
  it("hides the More button when no handler is given", () => {
    render(MobileTabBar, {
      entries: groups[0]!.entries,
      current: "/",
      label: "Navigation mobile",
    });
    const bar = screen.getByRole("navigation", { name: "Navigation mobile" });
    expect(within(bar).queryByRole("button", { name: "Plus" })).toBeNull();
  });
});

describe("Colophon", () => {
  // req: ENF-LEG-012
  it("says the licence, with the reader-light link and the source of the running version", () => {
    render(Colophon, { sourceUrl: "https://example.org/src", named: true });
    const footer = screen.getByRole("contentinfo");
    expect(footer).toHaveTextContent("Shelfhold, logiciel libre (AGPL-3.0)");
    expect(footer).not.toHaveTextContent("Achevé");
    expect(
      within(footer).getByRole("link", { name: "Code source" }),
    ).toHaveAttribute("href", "https://example.org/src");
    expect(
      within(footer).getByRole("link", { name: "Version liseuse" }),
    ).toHaveAttribute("data-sveltekit-reload");
  });

  // req: EF-UX-005
  it("names no product before anybody has signed in: the licence and the source stay, worded without the name", () => {
    render(Colophon, { sourceUrl: "https://example.org/src" });
    const footer = screen.getByRole("contentinfo");
    expect(footer).toHaveTextContent("Logiciel libre (AGPL-3.0)");
    expect(footer.textContent).not.toMatch(/Shelfhold/i);
    expect(within(footer).getByRole("link", { name: "Code source" })).toBeInTheDocument();
  });

  // req: EF-UX-005
  it("offers no reader-light link when told not to (a child's screens)", () => {
    render(Colophon, { sourceUrl: "https://example.org/src", liteHref: null });
    expect(screen.queryByRole("link", { name: "Version liseuse" })).toBeNull();
    expect(screen.getByRole("link", { name: "Code source" })).toBeInTheDocument();
  });
});

describe("Shelf and DataTable", () => {
  // req: ENF-A11Y-001
  it("a shelf is a named list of volumes", () => {
    render(Shelf, {
      label: "Arrivé récemment",
      busy: true,
      children: html('<div role="listitem">Un</div>'),
    });
    const shelf = screen.getByRole("list", { name: "Arrivé récemment" });
    expect(within(shelf).getAllByRole("listitem")).toHaveLength(1);
    expect(shelf).toHaveAttribute("aria-busy", "true");
  });

  // req: ENF-A11Y-002
  it("a shelf is one stop of the Tab key; the arrow keys cross its covers", async () => {
    render(Shelf, {
      label: "Arrivé récemment",
      children: html(
        '<div role="listitem"><a class="volume__link" href="/a" aria-label="A"></a><a class="volume__link" href="/b" aria-label="B"></a><a class="volume__link" href="/c" aria-label="C"></a></div>',
      ),
    });
    const [a, b, c] = ["A", "B", "C"].map((name) => screen.getByRole("link", { name }));
    expect([a, b, c].map((link) => link!.tabIndex)).toEqual([0, -1, -1]);
    await userEvent.tab();
    expect(a).toHaveFocus();
    await userEvent.keyboard("{ArrowRight}{ArrowRight}");
    expect(c).toHaveFocus();
    expect([a, b, c].map((link) => link!.tabIndex)).toEqual([-1, -1, 0]);
    await userEvent.keyboard("{ArrowRight}"); // nothing further: it stays
    expect(c).toHaveFocus();
    await userEvent.keyboard("{Home}");
    expect(a).toHaveFocus();
    await userEvent.tab(); // leaves the shelf, not on to the next cover
    expect(b).not.toHaveFocus();
    expect(c).not.toHaveFocus();
  });

  // req: ENF-A11Y-004
  it("a register: a caption, column headers, a label on every cell for the phone, the empty state", () => {
    const columns = [
      { key: "title", label: "Titre", primary: true },
      { key: "size", label: "Taille", num: true },
      { key: "go", label: "Actions", actions: true, hideLabel: true },
    ];
    const { unmount } = render(DataTable, {
      caption: "Exports",
      columns,
      rows: [{ id: 1, title: "Famille", size: "2 Go", go: "" }],
      key: (row: { id: number }) => row.id,
      selected: () => true,
    } as never);
    const table = screen.getByRole("table", { name: "Exports" });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((h) => h.textContent?.trim()),
    ).toEqual(["Titre", "Taille", "Actions"]);
    const cells = within(table).getAllByRole("cell");
    expect(cells[0]).not.toHaveAttribute("data-label"); // the name of the row
    expect(cells[1]).toHaveAttribute("data-label", "Taille");
    expect(cells[1]).toHaveClass("num");
    expect(within(table).getAllByRole("row")[1]).toHaveAttribute(
      "aria-selected",
      "true",
    );
    unmount();
    render(DataTable, {
      caption: "Exports",
      columns,
      rows: [],
      key: () => 0,
      empty: html("<p>Aucun export</p>"),
    } as never);
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.getByText("Aucun export")).toBeInTheDocument();
  });
});

describe("SettingsForm", () => {
  // req: ENF-A11Y-004
  it("is a named form whose save button ends it, keeps its label while saving, and a danger zone apart", async () => {
    const onsubmit = vi.fn();
    render(SettingsForm, {
      label: "Notifications",
      saveLabel: "Enregistrer",
      onsubmit,
      children: html('<div class="setting">Réglage</div>'),
      danger: html("<p>Supprimer le profil</p>"),
      dangerTitle: "Zone dangereuse",
    });
    expect(
      screen.getByRole("form", { name: "Notifications" }),
    ).toBeInTheDocument();
    const save = screen.getByRole("button", { name: "Enregistrer" });
    expect(save).toHaveAttribute("type", "submit");
    expect(save).toHaveClass("main-action");
    await userEvent.click(save);
    expect(onsubmit).toHaveBeenCalledOnce();
    expect(
      screen.getByRole("region", { name: "Zone dangereuse" }),
    ).toHaveTextContent("Supprimer le profil");
  });
});

describe("ErrorScreen", () => {
  // req: EF-UX-003
  it("tells the kind of the failure from the status and the network", () => {
    expect(errorKind(404, true)).toBe("not-found");
    expect(errorKind(403, true)).toBe("forbidden");
    expect(errorKind(401, true)).toBe("signed-out");
    expect(errorKind(500, true)).toBe("server");
    expect(errorKind(404, false)).toBe("offline");
  });

  // req: EF-UX-003
  it("404: the missing volume, a search and the way home, never the raw message", () => {
    render(ErrorScreen, { status: 404, path: "/serie/7f3a", signedIn: true });
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "Ce volume n’est pas sur l’étagère",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("/serie/7f3a")).toBeInTheDocument();
    expect(screen.getByRole("search")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Revenir à l’accueil" }),
    ).toHaveAttribute("href", "/");
    expect(document.body.textContent).not.toMatch(/[{}]|Not Found/);
  });

  // req: EF-UX-003
  it("404 on an address that names no book does not talk of a book, nor print the path to a child", () => {
    const { unmount } = render(ErrorScreen, { status: 404, path: "/admin", signedIn: true });
    expect(
      screen.getByRole("heading", { level: 1, name: "Cette page n’existe pas" }),
    ).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/volume|étagère/);
    expect(screen.getByText("/admin")).toBeInTheDocument();
    unmount();
    render(ErrorScreen, { status: 404, path: "/admin", signedIn: true, child: true });
    expect(
      screen.getByRole("heading", { level: 1, name: "Cette page n’existe pas" }),
    ).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("/admin");
    expect(document.body.textContent).not.toContain("Erreur 404 ·");
    expect(document.body.textContent).toContain("Oups, cette page n’existe pas");
  });

  // req: EF-UX-003
  it("404 on a book address keeps the missing volume wording, for a child too", () => {
    render(ErrorScreen, { status: 404, path: "/oeuvre/abc", signedIn: true, child: true });
    expect(
      screen.getByRole("heading", { level: 1, name: "Ce livre n’est pas sur l’étagère" }),
    ).toBeInTheDocument();
  });

  // req: EF-UX-003, EF-UX-005
  it("403 for a child: shelved higher, and « ask a parent »", () => {
    render(ErrorScreen, { status: 403, signedIn: true, child: true });
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "Ce livre est rangé plus haut que ta bibliothèque",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Demander à un parent" }),
    ).toHaveAttribute("href", "/chercher");
    expect(
      screen.getByRole("link", { name: "Retour à ma bibliothèque" }),
    ).toHaveAttribute("href", "/");
  });

  // req: EF-UX-003
  it("401: the sign-in page of the server; 500: try again with the incident id", () => {
    const { unmount } = render(ErrorScreen, { status: 401 });
    expect(screen.getByRole("link", { name: "Se connecter" })).toHaveAttribute(
      "data-sveltekit-reload",
    );
    unmount();
    render(ErrorScreen, { status: 500, incident: "req-9" });
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "Une étagère s’est effondrée",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Réessayer" }),
    ).toBeInTheDocument();
    expect(screen.getByText("req-9")).toBeInTheDocument();
  });
});

describe("PageHead", () => {
  // req: EF-UX-005
  it("has the one level-one heading, the way back as links and the current place marked", () => {
    render(PageHead, {
      title: "Santé",
      lede: "Tout tourne.",
      crumbs: [{ label: "Instance", href: "/reglages" }, { label: "Santé" }],
    });
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(
      screen.getByRole("heading", { level: 1, name: "Santé" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Instance" })).toHaveAttribute(
      "href",
      "/reglages",
    );
    expect(
      screen.getByText("Santé", { selector: '[aria-current="page"]' }),
    ).toBeInTheDocument();
    expect(screen.getByText("Tout tourne.")).toBeInTheDocument();
  });

  // req: EF-UX-005
  it("draws no running head without a way back, and the actions beside the title", () => {
    render(PageHead, {
      title: "Sources",
      actions: html('<a href="/sante">Santé</a>'),
    });
    expect(screen.queryByRole("navigation")).toBeNull();
    expect(screen.getByRole("link", { name: "Santé" })).toBeInTheDocument();
  });
});

describe("StatBar", () => {
  // req: EF-UX-005
  it("prints each figure under its label, and a tone is an icon and words, never a colour alone", () => {
    render(StatBar, {
      label: "Chiffres clés",
      stats: [
        {
          label: "Sources",
          value: "5 sur 6",
          note: "1 en difficulté",
          tone: "warning",
        },
        { label: "Tâches", value: "14" },
      ],
    });
    const group = screen.getByText("5 sur 6").closest("dl") as HTMLElement;
    expect(group).toHaveAttribute("aria-label", "Chiffres clés");
    expect(within(group).getByText("5 sur 6")).toBeInTheDocument();
    const note = within(group).getByText("1 en difficulté");
    expect(note.querySelector('[data-icon="alert"]')).not.toBeNull();
    expect(within(group).getByText("14")).toBeInTheDocument();
  });
});

describe("ErrorScreen, the text of a 500", () => {
  // req: EF-UX-003
  it("points to the id below only when there is one", () => {
    const { unmount } = render(ErrorScreen, { status: 500 });
    expect(screen.queryByText(/ci-dessous/)).toBeNull();
    unmount();
    render(ErrorScreen, { status: 500, incident: "req-5" });
    expect(screen.getByText(/ci-dessous/)).toBeInTheDocument();
    expect(screen.getByText("req-5")).toBeInTheDocument();
  });
});
