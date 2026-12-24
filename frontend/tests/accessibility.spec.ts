import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

async function signIn(page: Page, email = "exporter@kovai.in") {
  await page.getByRole("button", { name: "Open organization profile and desk preferences" }).click();
  await page.getByRole("button", { name: /Sign in/i }).first().click();
  await page.getByLabel("Work email").fill(email);
  await page.getByLabel("Password").fill(process.env.TRADEBRIDGE_DEMO_PASSWORD ?? "");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByText(/Signed in as/i).first()).toBeVisible({ timeout: 20_000 });
}

/** Visible form controls and buttons that a screen reader would announce with no name. */
async function unnamedControls(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const out: string[] = [];
    const visible = (el: Element) => {
      const r = (el as HTMLElement).getBoundingClientRect();
      const s = getComputedStyle(el as HTMLElement);
      return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none";
    };
    const nameOf = (el: HTMLElement): string => {
      const labelledby = el.getAttribute("aria-labelledby");
      if (labelledby) return labelledby.split(/\s+/).map((id) => document.getElementById(id)?.textContent ?? "").join(" ").trim();
      return (
        el.getAttribute("aria-label") ||
        (el as HTMLInputElement).labels?.[0]?.textContent ||
        el.getAttribute("title") ||
        el.getAttribute("placeholder") ||
        el.textContent ||
        ""
      ).trim();
    };
    document.querySelectorAll<HTMLElement>("input:not([type=hidden]):not([type=file]), select, textarea, button, a[href]").forEach((el) => {
      if (!visible(el)) return;
      if (!nameOf(el)) out.push(`${el.tagName.toLowerCase()} ${el.className.toString().slice(0, 60)}`);
    });
    return out;
  });
}

test.describe("Accessibility basics and new panels", () => {
  test("Opportunities: your-numbers form, outlook panel and routes have named controls", async ({ page }) => {
    await page.goto("/?tab=opportunities", { waitUntil: "domcontentloaded" });
    await expect(page.getByText("Your numbers")).toBeVisible({ timeout: 30_000 });
    await page.getByPlaceholder("e.g. 12.50").fill("9");
    await page.getByRole("button", { name: "Apply" }).click();
    await expect(page.getByText(/Margins use your cost of \$9/)).toBeVisible();
    await expect(page.getByText(/Past, present & outlook/)).toBeVisible({ timeout: 30_000 });
    expect(await unnamedControls(page)).toEqual([]);
  });

  test("Landed cost shows transport options with the method caveat", async ({ page }) => {
    await page.goto("/?tab=landed-cost", { waitUntil: "domcontentloaded" });
    await expect(page.getByText(/Transport options/)).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText("No direct road route").first()).toBeVisible();
    await expect(page.getByText(/Indicative only/)).toBeVisible();
  });

  test("Signed-in: notification bell, KYB and team panels render and are labelled", async ({ page }) => {
    await page.goto("/integrations", { waitUntil: "domcontentloaded" });
    await signIn(page);
    await expect(page.getByRole("button", { name: /^Notifications/ })).toBeVisible();
    await expect(page.getByText("Business verification (KYB)")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Team" })).toBeVisible();
    await page.getByRole("button", { name: /^Notifications/ }).click();
    await expect(page.getByText(/Nothing yet\.|Mark all read/).first()).toBeVisible();
    await page.keyboard.press("Escape");
    expect(await unnamedControls(page)).toEqual([]);
  });

  test("Orders: the dispute dialog validates inline, closes on Escape and has no unnamed controls", async ({ page }) => {
    await page.goto("/?tab=orders", { waitUntil: "domcontentloaded" });
    await signIn(page);
    await page.getByRole("button", { name: "Raise a dispute" }).first().click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "Send dispute" }).click();
    await expect(dialog.getByRole("alert")).toContainText("Enter at least 5 characters");
    expect(await unnamedControls(page)).toEqual([]);
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
  });

  test("Alerts: an invalid destination or threshold is explained next to the field", async ({ page }) => {
    await page.goto("/integrations", { waitUntil: "domcontentloaded" });
    await signIn(page);
    await page.getByLabel("Destination (ISO-2)").fill("G");
    await expect(page.getByText("Use a 2-letter country code, for example GB.")).toBeVisible();
    await page.getByLabel("Destination (ISO-2)").fill("GB");
    await page.getByLabel("Threshold", { exact: true }).fill("abc");
    await expect(page.getByText("Enter a number, 0 or more.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Add alert" })).toBeDisabled();
  });

  test("Team and connector forms explain bad input next to the field", async ({ page }) => {
    await page.goto("/integrations", { waitUntil: "domcontentloaded" });
    await signIn(page);
    await page.getByLabel("Teammate email").fill("not-an-email");
    await expect(page.getByText("Enter a valid email address.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Invite" })).toBeDisabled();
    await page.getByLabel("Teammate email").fill("colleague@company.example");
    await expect(page.getByRole("button", { name: "Invite" })).toBeEnabled();

    await page.getByLabel("Connector label").fill("Orders feed");
    await page.getByLabel("Integration type").click();
    await page.getByRole("option", { name: /Webhook/ }).click();
    await page.getByLabel(/Webhook URL/).fill("http://insecure.example/hook");
    await expect(page.getByText("The URL must start with https://.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Create connector" })).toBeDisabled();
    await page.getByLabel(/Webhook URL/).fill("https://hooks.company.example/trade");
    await expect(page.getByRole("button", { name: "Create connector" })).toBeEnabled();
  });

  test("Orders: the supplier confirms a declared payment, with inline validation and a visible result", async ({ page }) => {
    await page.goto("/?tab=orders", { waitUntil: "domcontentloaded" });
    await signIn(page);
    // po_2 is seeded with $5,000 declared by the buyer; po_1 has nothing declared, so only one confirm button exists
    await expect(page.getByText(/declared \$5,000/)).toBeVisible({ timeout: 20_000 });
    await page.getByRole("button", { name: "Confirm payment received" }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByText("The buyer declared $5,000.")).toBeVisible();
    const amount = dialog.getByLabel(/Total received in your account/);
    await amount.fill("6000");
    await dialog.getByRole("button", { name: "Confirm", exact: true }).click();
    await expect(dialog.getByRole("alert")).toContainText("Must be at most 5,000");
    await amount.fill("0");
    await dialog.getByRole("button", { name: "Confirm", exact: true }).click();
    await expect(dialog.getByRole("alert")).toContainText("Must be greater than 0");
    expect(await unnamedControls(page)).toEqual([]);
    await amount.fill("2500");
    await dialog.getByRole("button", { name: "Confirm", exact: true }).click();
    await expect(dialog).toBeHidden();
    await expect(page.getByText("Payment: part paid")).toBeVisible({ timeout: 20_000 });
    await expect(page.getByText(/received \$2,500 of \$12,000/)).toBeVisible();
  });

  test("KYB: a verified organisation sees its status and cannot re-upload documents", async ({ page }) => {
    await page.goto("/integrations", { waitUntil: "domcontentloaded" });
    await signIn(page);
    await expect(page.getByText("Kovai Precision Drives Pvt Ltd").first()).toBeVisible({ timeout: 20_000 });
    await expect(page.getByText("Verified", { exact: true })).toBeVisible();
    await expect(page.getByText(/Upload registration certificate/)).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Submit for review" })).toHaveCount(0);
  });

  test("KYB: an unverified organisation uploads a document and submits it for review", async ({ page }) => {
    await page.goto("/integrations", { waitUntil: "domcontentloaded" });
    await signIn(page, "owner@newco.in");
    await expect(page.getByText("Newco Spices Pvt Ltd").first()).toBeVisible({ timeout: 20_000 });
    await expect(page.getByText("Not submitted")).toBeVisible();
    await expect(page.getByText("No documents uploaded yet.")).toBeVisible();
    const submit = page.getByRole("button", { name: "Submit for review" });
    await expect(submit).toBeDisabled();
    await page.locator('input[type="file"][accept=".pdf,.png,.jpg,.jpeg"]').setInputFiles({
      name: "registration.pdf", mimeType: "application/pdf",
      buffer: Buffer.from("%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"),
    });
    await expect(page.getByText(/registration\.pdf/)).toBeVisible({ timeout: 20_000 });
    await expect(submit).toBeEnabled();
    await submit.click();
    await expect(page.getByText("With a reviewer")).toBeVisible({ timeout: 20_000 });
    await expect(page.getByText(/Upload registration certificate/)).toHaveCount(0); // locked while a reviewer has it
    expect(await unnamedControls(page)).toEqual([]);
  });
});
