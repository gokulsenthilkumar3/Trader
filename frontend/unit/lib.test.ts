import assert from "node:assert/strict";
import { test } from "node:test";
import { validateField } from "../src/lib/formValidation.ts";
import { cronError, emailError, httpsUrlError, noteError } from "../src/lib/formChecks.ts";
import { fieldSourceLabel, formatMoney, formatPct, isAverageOnlyTariff } from "../src/lib/format.ts";

const amount = { name: "amount", label: "Amount", kind: "number" as const, min: 0, max: 1000 };
const reason = { name: "reason", label: "Reason", kind: "textarea" as const, minLength: 5 };

test("number fields reject blanks, non-numbers, zero and amounts above the maximum", () => {
  assert.equal(validateField(amount, ""), "Enter a number.");
  assert.equal(validateField(amount, "abc"), "Enter a number.");
  assert.equal(validateField(amount, "0"), "Must be greater than 0.");
  assert.equal(validateField(amount, "1000.01"), "Must be at most 1,000.");
  assert.equal(validateField(amount, " 250.5 "), "");
});

test("text fields count trimmed characters", () => {
  assert.equal(validateField(reason, "   hi  "), "Enter at least 5 characters.");
  assert.equal(validateField(reason, "  long enough "), "");
  assert.equal(validateField({ name: "n", label: "N", kind: "text" }, "  "), "Enter at least 1 characters.");
});

test("money is converted with the given rate and falls back to USD", () => {
  assert.equal(formatMoney(1234.5), "$1,235");
  assert.equal(formatMoney(10, "INR", { INR: 83 }), "₹830.00");
  assert.equal(formatMoney(10, "ZZZZZ", {}), "ZZZZZ10");
});

test("percent change shows a direction arrow unless asked not to", () => {
  assert.equal(formatPct(3.14159), "▲3.1%");
  assert.equal(formatPct(-2), "▼2.0%");
  assert.equal(formatPct(-2, false), "-2.0%");
});

test("only the World Bank country-mean fallback is flagged as average-only", () => {
  assert.equal(isAverageOnlyTariff("WORLD_BANK_WDI_APPLIED_MEAN"), true);
  for (const s of ["WITS_TRAINS", "EU_TARIC", "WTO_INDIA_FTA_SCHEDULES", "", null, undefined]) assert.equal(isAverageOnlyTariff(s), false);
});

test("form checks explain what is wrong and accept good input", () => {
  assert.equal(emailError(""), "");
  assert.equal(emailError("a@b.co"), "");
  assert.equal(emailError("a@b"), "Enter a valid email address.");
  assert.equal(httpsUrlError("https://hooks.example/x"), "");
  assert.equal(httpsUrlError("http://hooks.example/x"), "The URL must start with https://.");
  assert.equal(httpsUrlError("hooks.example"), "Enter a full URL such as https://hooks.company.example/trade.");
  assert.equal(cronError("0 9 * * 1"), "");
  assert.equal(cronError("0 9 * *"), "Use five fields, for example 0 9 * * 1.");
  assert.equal(noteError("too short"), "Write at least 10 characters.");
  assert.equal(noteError("a clear reason"), "");
});

test("a country value with no recorded source is shown as an unverified placeholder", () => {
  const sources = { standard_vat_pct: { source: "Federal Tax Authority", as_of: "2026-08-19" }, import_gdp_pct: { source: "World Bank WDI", year: 2023 } };
  assert.deepEqual(fieldSourceLabel(sources, "standard_vat_pct"), { verified: true, text: "Federal Tax Authority (2026-08-19)" });
  assert.deepEqual(fieldSourceLabel(sources, "import_gdp_pct"), { verified: true, text: "World Bank WDI (2023)" });
  for (const s of [sources, null, undefined, {}]) assert.deepEqual(fieldSourceLabel(s, "applied_tariff_mean_pct"), { verified: false, text: "Unverified placeholder" });
});
