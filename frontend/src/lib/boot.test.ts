import { readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { screen } from "@testing-library/svelte";
import { hideBoot, showBoot } from "./boot.ts";

afterEach(() => hideBoot());

describe("the screen drawn while the shell opens", () => {
  // req: EF-UX-003
  it("says at once, with the masthead, that the library is opening, then gives way", () => {
    showBoot();
    showBoot(); // twice draws it once
    expect(screen.getAllByRole("status")).toHaveLength(1);
    expect(screen.getByRole("status")).toHaveTextContent(
      "Ouverture de la bibliothèque…",
    );
    expect(screen.getByRole("banner")).toHaveTextContent("Shelfhold");
    hideBoot();
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.queryByRole("banner")).toBeNull();
  });

  // req: EF-UX-003
  it("takes the place of the line app.html draws before any script ran: never a blank page", () => {
    const html = readFileSync(join(process.cwd(), "src", "app.html"), "utf8");
    expect(html).toMatch(/<link rel="stylesheet" href="\/boot\.css" \/>/);
    expect(html).toMatch(
      /<div id="boot-static" class="boot-static" role="status"/,
    );
    // a visitor not signed in sees this too: no name, no logo before the sign-in page
    const line = html.slice(
      html.indexOf('<div id="boot-static"'),
      html.indexOf("</div>", html.indexOf('<div id="boot-static"')),
    );
    expect(line).not.toMatch(/Shelfhold|<img|<svg/i);
    expect(statSync(join(process.cwd(), "static", "boot.css")).isFile()).toBe(
      true,
    );
    document.body.insertAdjacentHTML(
      "afterbegin",
      '<div id="boot-static" role="status"></div>',
    );
    showBoot();
    expect(document.getElementById("boot-static")).toBeNull();
    expect(screen.getAllByRole("status")).toHaveLength(1);
    expect(screen.getByRole("status")).toHaveTextContent(
      "Ouverture de la bibliothèque…",
    );
  });
});
