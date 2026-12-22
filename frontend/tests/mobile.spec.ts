import { expect, test } from "@playwright/test";

// The smallest common phone width (320px). A phone-width screen must never need sideways scrolling for the page itself (wide tables scroll inside their own box).
test.use({ viewport: { width: 320, height: 640 } });

const PAGES = [
  { url: "/?tab=opportunities", name: "Opportunities" },
  { url: "/?tab=landed-cost", name: "Landed cost" },
  { url: "/?tab=fta", name: "FTA matrix" },
  { url: "/?tab=marketplace", name: "Marketplace" },
  { url: "/?tab=orders", name: "Orders" },
  { url: "/?tab=advisor", name: "Advisor" },
  { url: "/integrations", name: "Integrations" },
  { url: "/reports", name: "Reports" },
];

for (const p of PAGES) {
  test(`${p.name}: no sideways page scroll and nothing cut off on a 320px screen`, async ({ page }) => {
    await page.goto(p.url, { waitUntil: "domcontentloaded" });
    await page.waitForLoadState("networkidle", { timeout: 30_000 }).catch(() => undefined);
    const over = await page.evaluate(() => {
      const doc = document.documentElement;
      const wide = doc.scrollWidth - window.innerWidth;
      // elements that stick out past the right edge and are not inside a scrollable container
      const offenders: string[] = [];
      for (const el of Array.from(document.querySelectorAll<HTMLElement>("body *"))) {
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.right <= window.innerWidth + 1) continue;
        let p: HTMLElement | null = el.parentElement;
        let scrollable = false;
        while (p && p !== document.body) {
          const o = getComputedStyle(p).overflowX;
          if (o === "auto" || o === "scroll" || o === "hidden" || o === "clip") { scrollable = true; break; }
          p = p.parentElement;
        }
        const pos = getComputedStyle(el).position;
        if (!scrollable && pos !== "fixed" && pos !== "absolute") offenders.push(`${el.tagName.toLowerCase()}.${String(el.className).split(" ")[0]} right=${Math.round(r.right)}`);
      }
      return { wide, offenders: offenders.slice(0, 5) };
    });
    expect(over.wide, `page is ${over.wide}px wider than the screen; offenders: ${over.offenders.join(", ")}`).toBeLessThanOrEqual(1);
  });
}
