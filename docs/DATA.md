# Data sources

Where each number comes from, how to load it and where it falls short. Run every command from `backend/`.

## Full global trade coverage (no API key)

`scripts/ingest_baci.py` loads CEPII BACI, the reconciled UN Comtrade dataset: every country and all 6,897 HS6 codes, bilateral, for 2022 to 2024. The data is free and needs no key.

1. Download `BACI_HS22_V202601.zip` (about 300 MB) from https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=37 and cite Gaulier & Zignago (2010).
2. Run `uv run alembic upgrade head`, then `uv run python -m scripts.ingest_baci --zip <path>`. It takes about 10 minutes and the SQLite file grows to about 2.5 GB. Use PostgreSQL for production.

BACI reports weight, not units, so unit prices are shown per kg unless a product's unit weight is known. Flows under $100k are not stored and count as "no meaningful trade". Rows from other sources are never overwritten.

## Tariffs and trade agreements (no API key)

`uv run python -m scripts.ingest_wits_tariffs` loads each country's applied MFN tariff at HS6 (simple average, minimum and maximum over national tariff lines) from World Bank WITS/TRAINS, one request per country. It takes about an hour for ~220 reporters. The EU is one reporter whose schedule is copied to the 27 member states. `uv run python -m scripts.ingest_wits_preferences` finds which partners each importer gives preferential rates to (FTAs, customs unions, GSP).

Landed cost uses, in order: a curated row for the exact lane, the importer's WITS MFN rate, then the World Bank country mean (flagged as a fallback). A preferential rate for one lane is fetched from WITS the first time that lane is calculated and cached. WITS preferential data stops around 2021, rates are HS6 averages, and tariff-rate quotas and specific duties are not modelled, so confirm with a customs broker before quoting.

Other scripts: `scripts.reconcile_comtrade_world_rows --zip <BACI zip>` replaces legacy Comtrade world rows with BACI figures. The country flag font in `frontend/public/fonts` is Twemoji (CC-BY 4.0).

## Preferential duties and freight

* **UK and US preferences** come straight from the official tariff authorities (UK Trade Tariff API and the USITC Harmonized Tariff Schedule), looked up per lane and cached. WITS has no recent preference data for these two importers. The US lookup covers programmes that name the exporter's country (FTAs, USMCA, CAFTA-DR); GSP, AGOA and CBERA lists, Section 232/301 and other additional duties are NOT modelled and never added, but when the official HTS footnotes for a product cite chapter 99 provisions, the result names them in a warning. Specific or compound duties (for example 3% + 2 GBP/100 kg) are skipped rather than guessed.
* **WITS reporter codes:** WITS needs zero-padded three-digit country codes (036, not 36). A bug dropped the leading zero, so every importer with a code below 100 (Australia, Brazil, Argentina, Bangladesh, Afghanistan and others, about 80 in all) silently fell back to a country-wide average. Fixed and reloaded; a test guards it. Importers that publish no schedule to WITS still fall back to the World Bank country average and say so (`mfn_country_mean_fallback`). Mexico and Singapore have no preference rows in WITS; India has no FTA with Mexico, and Singapore's tariff is almost entirely 0%.
* **Freight** has no free live index. Without a lane benchmark the estimate is scaled by distance and the result states a typical quote range (+/-35% sea, +/-25% air). Entering the forwarder's quote replaces it.
* **EU preferences** come from the official TARIC "Duties Import" export (DG TAXUD), republished unmodified by the open `taric-opendata` mirror. Load them with `uv run python -m scripts.ingest_eu_taric --download` (monthly); about 816,000 HS6 lanes for 141 exporters, applied to all 27 member states, with heading- and chapter-level rows expanded to the HS6 codes beneath them. Countries named individually (Japan, Korea, Vietnam, Canada, the UK, ...) and groups whose members the data lists (Mercosur, Central America, EEA, Western Balkans, CARIFORUM, SADC and ESA EPAs) are used. **GSP, GSP+ and Everything But Arms** are applied to every member country listed in the export's own composition sheet (11 GSP, 8 GSP+, 46 EBA), minus the Commission's per-product exclusions, so graduated goods get no rate (for example Indian cars and machinery, or Cambodian garments and footwear, which the EU partly withdrew in 2020). A partly excluded HS6 code is dropped whole, which can understate a preference but never overstate it. Rules-of-origin and proof requirements are not checked. Compound/specific duties and quota-only preferences are skipped. The result names TARIC as its source.
* **Territories inside another customs area** (Puerto Rico, the French overseas departments, Monaco, San Marino, Andorra, Aland, the Isle of Man, Jersey, Guernsey, Svalbard) apply their parent area's tariff, and the result says so. 196 of 249 countries and territories now have a real applied-tariff schedule (plus those above that borrow their parent's). Iraq, Eritrea, Turkmenistan, South Sudan, North Korea, the Marshall Islands, Tuvalu and a few small territories publish nothing to WITS and still use the World Bank country average, labelled as a fallback.
* **Observed freight (US-bound lanes):** `uv run python -m scripts.ingest_us_freight --download 2025` loads the US Census Bureau's monthly merchandise import file (about 290 MB, no key) and turns its real *import charges* (freight, insurance and related charges), shipping weight and value into $/kg per origin country, HS6 and mode (sea, air) - 67k cells for 191 origins. For lanes into the United States landed cost uses this observed average instead of the benchmark and says so, with the tonnage behind it. It is an average over many shipments (thin cells under 20 t are dropped), so a forwarder quote can still differ. Lanes into other destinations keep the benchmark and its quote range; no free source of observed freight exists for them.
* **Distance scaling of the freight benchmark** now uses the elasticity measured on the Census data (cost per kg grows about distance^0.25 by sea and distance^0.33 by air, within the same product) instead of scaling proportionally to distance, bounded 0.6x to 1.8x.

## Country reference data (VAT, tariff mean, currency, entry ease)

`uv run python -m scripts.ingest_country_reference` (add `--dry-run` to preview). Before it, most countries carried invented defaults: 15% VAT, a 6% average tariff, a flat 34% import share, USD as the currency and an entry-ease score taken from four income buckets. It now loads:

* **VAT/GST standard rate** from the vatestimator.com open API (free with attribution; every row names the national tax authority and an official page). I cross-checked it against an independent CC BY file (40 countries, no disagreement) and the EU member-state rates (27 of 27 agree); it also corrected two stale rates in a third dataset (Estonia 24%, Romania 21%). The US shows 0% (no federal VAT; state sales tax is not charged at import). Brazil (17%, ICMS varies by state) and Malaysia (10% sales tax, no VAT) are indicative and say so.
* **MFN simple-mean tariff** (not the "applied" mean, which already nets off preferences and understates the duty for an exporter with no trade deal; Germany is 5.2% MFN against 1.95% applied) and **imports as % of GDP** from World Bank WDI (latest non-empty year), and **customs clearance efficiency** from the World Bank Logistics Performance Index (1-5 rescaled to 0-100), which replaces the income-bucket entry-ease score where it exists.
* **Currency** per country (mledoze/countries) and its exchange rate from the existing `fx_rates` table; territories that had no region ("Global") get one from the UN geoscheme.

Provenance is stored in `countries.field_sources`. A value with no entry there is an unverified placeholder, and the landed-cost result says so ("No verified VAT/GST rate is on file for ...") and the country page shows "Unverified placeholder". Some countries (Cuba, North Korea, Somalia and a few small territories) have no published rate in any source and stay flagged.

The BACI trade loader now maps countries by ISO3 when CEPII's ISO2 is blank. CEPII's own file has a blank ISO2 for Namibia, so Namibia was missing from every trade table, and Taiwan (UN code 490 "Other Asia, nes") was dropped too. Re-run `scripts.ingest_baci` after upgrading to add them.

## Non-tariff measures

`uv run python -m scripts.ingest_ntm` loads UNCTAD's public TRAINS indicators from WITS: for 75 importers (the EU counts once and is applied to all 27 members), the share of products in each sector that face sanitary/phytosanitary rules (A), technical standards and labelling (B), inspection formalities (C) or licences, quotas and bans (E). A landed-cost quote names the measure types that touch at least a quarter of the product's sector. Limits: the data is sector level, not product level (the product-level file needs a WITS login), the years run 2012-2017 and are shown in the warning, and SPS is only reported for animal, plant, food, hide and wood sectors because the source repeats blanket measures across every sector. It is a prompt to check the importer's rules, not a ruling on your product.

## Anti-dumping and countervailing duties (EU)

`uv run python -m scripts.ingest_trade_remedies --download` (or `--zip` with the TARIC export) reads the "Taric measures" workbook and keeps the anti-dumping, countervailing and Russia/Belarus additional duties in force today: about 2,200 origin x HS6 combinations (for example Chinese bicycles, 0% to 48.5% depending on the company). A landed-cost quote to any EU country names the duty and its range and says it is NOT in the duty shown, because the rate depends on the exporting company and often on the exact 10-digit code. The UK is covered too (254 origin x HS6 combinations): the Trade Remedies Authority publishes no bulk file, so `scripts.scan_uk_remedies` reads every commodity in the official UK Trade Tariff API (about 17,000 requests, 2-3 hours; run it monthly at most) and `ingest_trade_remedies --uk-scan` loads the result. The US is not covered: the USITC and Commerce sites refuse automated downloads and I did not work around that.

## HS editions

TradeBridge uses HS2022. `uv run python -m scripts.ingest_hs_concordance` loads the UN Statistics Division HS2022/HS2017 correspondence (5,613 pairs, keyless). `GET /v1/hs/translate?code=` maps either way, and a rejected old code now names its HS2022 replacement.

## Sanctions screening

`uv run python -m scripts.ingest_sanctions_lists` loads the public OFAC SDN list (entities and aliases) and the UN Security Council, UK (FCDO) and EU consolidated lists (about 43,000 names, keyless). A company whose name closely matches is moved to sanctions `review` when it submits for KYB, which blocks trading until a reviewer clears it with a written reason. This is name screening only. It tolerates misspellings and extra words, but it misses renamed or obfuscated entities and transliterations with no listed alias, it does not cover the US Entity List or other national lists, and a clean result is not a clearance. Reload the lists often and confirm against the official sources.

`GET /v1/companies` is public, but tax and registration numbers, contacts, sanctions status and risk score are returned only to the company itself and to reviewers.

Set `TRADEBRIDGE_LINK_SECRET` to sign emailed links (verify, reset, invite) with a key separate from the JWT secret, so rotating one does not invalidate the other. Falls back to the JWT secret when unset.

## Transport options

`GET /v1/routes/options?origin=IN&destination=DE` returns indicative sea and air distance and transit time from World Bank capital coordinates, flags landlocked countries, and offers a road option only across a shared land border; rail is shown as unmodelled. It is shown on the Landed cost tab and is not a quote or schedule.

## Data freshness

`GET /data-freshness` and the Integrations page show how old each loaded dataset is against its refresh interval (WITS tariffs 400 days, EU TARIC 45, sanctions lists 14, FX 3, US freight 500, BACI 500). `uv run python -m scripts.refresh_all --check` prints the same and exits 1 if anything is stale or missing; `--run` reloads the stale ones that have a loader command. It only reports and reloads; it never edits data on its own.
* **Road routes:** offered only between countries that share a land border (open `mledoze/countries` data, ODbL; mutual borders only, rebuilt with `scripts.build_country_borders`). Distance is capital-to-capital great circle x 1.3, truck speed 600 km/day plus 1-3 border days; there is no free truck-rate source, so no price is shown. Rail is not modelled and overland routes through third countries are not planned.

## Known gaps, researched and left open (December 2026)

* **Importers with no WITS schedule** (Iraq, Eritrea, Turkmenistan, South Sudan, North Korea, Marshall Islands, Tuvalu and a few small territories) keep the labelled World Bank country average, shown in the UI as "Country average only". No free national tariff file was found. The WTO tariff download facility has six-digit files, but it needs an account that only you can create.
* **Freight outside the US:** no other statistics office publishes freight charges by product and origin in a free bulk file (searched Eurostat, Australia, Canada, Japan; Stats NZ gives CIF and customs value without transport mode). Those lanes keep the benchmark with its quote-range warning.
* **Rail:** no open, licensed dataset of cross-border rail connections exists. Only national route totals (World Bank / UIC) and OpenStreetMap-derived research networks, which would have to be built and maintained. Rail stays unmodelled; road is offered only across a shared land border and is not priced.
* **US additional duties** (Section 232, 301 and country orders) are not added; the result names the chapter 99 provisions the official footnotes cite.
* **GSP, GSP+ and EBA rules of origin** are not checked.
