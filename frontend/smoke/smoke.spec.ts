import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { SMOKE_USER } from "./user";

/**
 * The whole path once (README "How to try it"): sign in, drop a packet, wait for the worker,
 * see the goods lines and the attention queue, review the XML and download the BG415A file.
 * The packet is the synthetic syn-basic-fca; its model answers are replayed (tools/e2e_stack.py).
 */
const PACKET = new URL("../../corpus/synthetic/packets/syn-basic-fca/files/", import.meta.url);
const FILES = ["01-invoice.pdf", "02-packing-list.pdf", "03-cmr.pdf", "04-freight-invoice.pdf"];
const en = JSON.parse(
  readFileSync(new URL("../src/i18n/en.json", import.meta.url), "utf-8"),
) as Record<string, string>;
const say = (key: string) => {
  const text = en[key];
  if (text === undefined) throw new Error(`no English message ${key}`);
  return text;
};

test("a dropped packet becomes a draft with a BG415A file", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("docuai.locale", "en"));

  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel(say("login.username")).fill(SMOKE_USER.username);
  await page.getByLabel(say("login.password")).fill(SMOKE_USER.password);
  await page.getByRole("button", { name: say("login.submit") }).click();
  await expect(page.getByRole("heading", { name: say("inbox.title") })).toBeVisible();

  await page
    .getByTestId("file-input")
    .setInputFiles(FILES.map((name) => fileURLToPath(new URL(name, PACKET))));
  await expect(page).toHaveURL(/\/packets\/[^/]+$/);

  // The worker reads the four documents; the draft fills in when it is done.
  await expect(page.getByRole("heading", { name: "Goods · 2 lines" })).toBeVisible({
    timeout: 90_000,
  });
  await expect(page.getByText(say("workspace.processing"))).toBeHidden();
  await expect(page.getByText(say("workspace.failed"))).toBeHidden();
  const goods = page.getByRole("table");
  await expect(goods).toContainText("Ball valve DN50");
  await expect(goods).toContainText("Gate valve DN80");

  const attention = page.getByRole("complementary", { name: say("workspace.attention.title") });
  await expect(attention.locator("article").first()).toBeVisible();

  await page.getByRole("button", { name: say("workspace.export"), exact: true }).click();
  const dialog = page.getByRole("dialog", { name: say("export.dialog.title") });
  const downloading = page.waitForEvent("download");
  await dialog.getByRole("button", { name: /^BG415A XML/ }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toMatch(/\.xml$/);
  const xml = readFileSync(await download.path(), "utf-8");
  expect(xml).toContain("<BG415A");
  expect(xml).toContain("Ball valve DN50");

  await dialog.getByRole("button", { name: say("xml.review") }).click();
  await expect(page.getByRole("heading", { name: say("xml.title") })).toBeVisible();
  await expect(page.getByText("Ball valve DN50").first()).toBeVisible();
});
