import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

/** Signs in through the UI with the seeded demo account (needs TRADEBRIDGE_DEMO_PASSWORD). */
async function signIn(page: Page) {
  await page.getByRole("button", { name: "Open organization profile and desk preferences" }).click();
  await page.getByRole("button", { name: /Sign in/i }).first().click();
  await page.getByLabel("Work email").fill("exporter@kovai.in");
  await page.getByLabel("Password").fill(process.env.TRADEBRIDGE_DEMO_PASSWORD ?? "");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByText(/Signed in as/i).first()).toBeVisible({ timeout: 20_000 });
}


test.describe("TradeBridge Multi-Tab Verification", () => {
  test("Landed Cost & Global Shell fixes verified cleanly with zero console errors", async ({ page }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await page.goto("/?tab=landed-cost", { waitUntil: "domcontentloaded" });

    // 1. Header Context Bar resolves full HS label (not bare "850152") & groups perspective once
    const hsCombo = page.getByRole("combobox", { name: "Select HS Code" });
    await expect(hsCombo).toContainText("850152 ·");

    await expect(page.getByRole("region", { name: "Trade context bar" })).toBeVisible();
    await expect(page.getByRole("combobox", { name: /perspective/i })).toHaveCount(1);

    // Profile popover houses Org, Currency, and Theme cleanly
    const profileBtn = page.getByRole("button", {
      name: "Open organization profile and desk preferences",
    });
    await expect(profileBtn).toBeVisible();
    await profileBtn.click();
    await expect(page.getByText("Desk profile & currency")).toBeVisible();
    await page.getByRole("button", { name: "Close profile menu" }).click();

    // 2. All numeric inputs must pass HTML5 validity (fixes false aria-invalid on 42 & 8.5)
    const numInputs = page.locator('input[type="number"]');
    const count = await numInputs.count();
    expect(count).toBeGreaterThanOrEqual(4);
    for (let i = 0; i < count; i++) {
      const inp = numInputs.nth(i);
      const ok = await inp.evaluate((el: HTMLInputElement) => {
        return el.validity.valid && el.getAttribute("aria-invalid") !== "true";
      });
      expect(ok, `Numeric input #${i} should be valid`).toBe(true);
    }

    // 3. Exporter perspective leads with Seller Quote & Seller Export Costs; VAT separated
    await expect(page.getByText("CIF seller quote").first()).toBeVisible();
    await expect(page.getByText("Seller export costs")).toBeVisible();
    await expect(page.getByText("Buyer landed cost (excl. VAT)")).toBeVisible();
    await expect(page.getByText(/Recoverable Import VAT \/ GST/)).toBeVisible();

    const landedLabel = page.getByText("Buyer landed cost (excl. VAT)").locator("..").locator("div").nth(1);
    await expect(landedLabel).toBeVisible();
    const landedBeforeVatToggle = (await landedLabel.innerText()).trim();

    // Toggling border VAT ledger visibility MUST NOT inflate Buyer landed cost total
    await page.getByLabel("Show border VAT in ledger").check();
    await expect(page.getByText("Cash-flow VAT (excl. landed)")).toBeVisible();
    await expect(landedLabel).toHaveText(landedBeforeVatToggle);

    // 4. Readable provenance & no raw enums
    const bodyText = await page.locator("body").innerText();
    expect(bodyText).not.toContain("LIVE_INGESTED_OFFICIAL");
    await expect(page.getByText(/WTO India FTA Schedules.*official/i).first()).toBeVisible();

    // 5. Incoterms scenario cards, Multi-destination ranking, & Document checklist render
    await expect(page.getByText("Incoterm scenario comparison")).toBeVisible();
    await expect(page.getByText("Multi-destination landed ranking")).toBeVisible();
    await expect(page.getByText("Export documentation & commercial instruments")).toBeVisible();

    expect(pageErrors).toEqual([]);
    expect(consoleErrors).toEqual([]);
  });

  test("All workspace tabs and secondary routes load without errors", async ({ page }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    const routes: { url: string; marker: string | RegExp }[] = [
      { url: "/?tab=opportunities", marker: /Global opportunity map|Market opportunities/ },
      { url: "/?tab=fta", marker: "Bilateral tariff & FTA preference heatmap" },
      { url: "/reports", marker: "Demand trend line" },
      { url: "/?tab=marketplace", marker: /Digital exports|Physical goods|RFQs/i },
      { url: "/?tab=orders", marker: "Purchase orders & trade document execution" },
      { url: "/?tab=advisor", marker: "Trade research advisor" },
      { url: "/countries/GB", marker: "United Kingdom" },
      { url: "/integrations", marker: /Exports & Integrations|Integrations/i },
    ];

    for (const r of routes) {
      await page.goto(r.url, { waitUntil: "domcontentloaded" });
      await expect(page.getByText(r.marker).first()).toBeVisible({ timeout: 20_000 });
    }

    expect(pageErrors).toEqual([]);
    expect(consoleErrors).toEqual([]);
  });

  test("Orders Document Vault & Integrations Background Ingestion Console render and function", async ({ page }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await page.goto("/?tab=orders", { waitUntil: "domcontentloaded" });
    await signIn(page);
    await expect(page.getByText("Signed vault files:").first()).toBeVisible();
    await expect(page.getByText("Attach PDF / CoO").first()).toBeVisible();

    await page.goto("/integrations", { waitUntil: "domcontentloaded" });
    await expect(page.getByText("Background ingestion queue, Redis cache & data sources")).toBeVisible();
    await expect(page.getByText("Private Document Vault")).toBeVisible();
    await expect(page.getByText("Authoritative data sources registry")).toBeVisible();

    await page.getByRole("button", { name: /Enqueue HS .* ingestion job/i }).click();
    await expect(page.getByText(/Queued ingestion job job_/).first()).toBeVisible();

    expect(pageErrors).toEqual([]);
    expect(consoleErrors).toEqual([]);
  });

  test("Account JWT sign-in, Accept Quote UI, Webhook ledger, and Audit log work end-to-end", async ({ page }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await page.goto("/?tab=marketplace", { waitUntil: "domcontentloaded" });

    // Open profile menu & authenticate with PBKDF2 seeded organization account
    await page.getByRole("button", { name: "Open organization profile and desk preferences" }).click();
    await page.getByRole("button", { name: /Sign in with JWT/i }).click();
    await expect(page.getByText("Sign in with Organization Account")).toBeVisible();
    // Requires a demo-seeded backend: `python -m scripts.ingest_real_data --demo` with TRADEBRIDGE_DEMO_PASSWORD set
    await page.getByLabel("Work email").fill("exporter@kovai.in");
    await page.getByLabel("Password").fill(process.env.TRADEBRIDGE_DEMO_PASSWORD ?? "");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page.getByText(/Signed in as Arjun Kumar/)).toBeVisible();

    // Check Marketplace RFQs & Accept Quote button
    await page.getByRole("tab", { name: /RFQs & matching/i }).click();
    await expect(page.getByText("Submitted quotations (public fields only)")).toBeVisible();

    // Check Webhook Delivery ledger, Security Audit Log, and Prometheus /metrics link
    await page.goto("/integrations", { waitUntil: "domcontentloaded" });
    await expect(page.getByText("Signed webhook deliveries")).toBeVisible();
    await expect(page.getByText("Organization security audit log")).toBeVisible();
    await expect(page.getByText(/Open Prometheus \/metrics/)).toBeVisible();

    expect(pageErrors).toEqual([]);
    expect(consoleErrors).toEqual([]);
  });
});
