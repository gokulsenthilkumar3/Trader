"use client";

import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useWorkspace } from "@/components/Providers";
import {
  Badge,
  Button,
  EmptyState,
  InputField,
  Modal,
  Panel,
  SearchInput,
  SelectCombobox,
  SelectOption,
  SkeletonRows,
  Tabs,
  inputClass,
  useToast,
} from "@/components/ui";
import { api, fieldErrorsOf } from "@/lib/api";
import { triggerServerExport } from "@/lib/export";
import { formatMoney } from "@/lib/format";
import type { IncotermType } from "@/lib/types";
import { ChevronLeft, ChevronRight, Download, Globe2, Plus, ShieldCheck, Tags } from "lucide-react";

type ListingCategoryId = "physical_goods" | "digital_exports" | "services" | "other";

export function MarketplaceTab() {
  const { hsCode, currency, actorOrg, openCountryDrawer, isAuthenticated } = useWorkspace();
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [section, setSection] = useState("listings");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [subcategoryFilter, setSubcategoryFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [countryFilter, setCountryFilter] = useState("");
  const [listingSearch, setListingSearch] = useState("");
  const [listingPage, setListingPage] = useState(1);

  const [createModalOpen, setCreateModalOpen] = useState(false);
  const [listingErrors, setListingErrors] = useState<Record<string, string>>({});
  const [rfqErrors, setRfqErrors] = useState<Record<string, string>>({});
  const [newListingTitle, setNewListingTitle] = useState("");
  const [newListingType, setNewListingType] = useState<"offer" | "demand">("offer");
  const [newListingCat, setNewListingCat] = useState<ListingCategoryId>("digital_exports");
  const [newListingSubcat, setNewListingSubcat] = useState("saas");
  const [newListingPrice, setNewListingPrice] = useState(1800);
  const [newListingUnit, setNewListingUnit] = useState("annual license");
  const [newListingDesc, setNewListingDesc] = useState("");
  const [newListingBuyers, setNewListingBuyers] = useState("US, GB, DE");

  const [selectedRfqId, setSelectedRfqId] = useState<string>("");
  const [newRfqTitle, setNewRfqTitle] = useState("");
  const [newRfqDest, setNewRfqDest] = useState("GB");
  const [newRfqQty, setNewRfqQty] = useState(500);
  const [newRfqTarget, setNewRfqTarget] = useState(55);
  const [newRfqIncoterm, setNewRfqIncoterm] = useState<IncotermType>("CIF");

  const [quotePrice, setQuotePrice] = useState(56);
  const [quoteFloor, setQuoteFloor] = useState(48);
  const [quoteLeadDays, setQuoteLeadDays] = useState(21);
  const [quoteNotes, setQuoteNotes] = useState("IEC certified production batch");

  const [negSellerQuote, setNegSellerQuote] = useState(58);
  const [negBuyerTarget, setNegBuyerTarget] = useState(52);
  const [negDestIso, setNegDestIso] = useState("GB");

  const [compName, setCompName] = useState("");
  const [compErrors, setCompErrors] = useState<Record<string, string>>({});
  const [compIso2, setCompIso2] = useState("IN");
  const [compRole, setCompRole] = useState("exporter");
  const [compIec, setCompIec] = useState("");
  const [compGst, setCompGst] = useState("");
  const [compConsent, setCompConsent] = useState(true);

  const fxQuery = useQuery({ queryKey: ["fx-rates"], queryFn: () => api.getFxRates() });
  const facetsQuery = useQuery({ queryKey: ["marketplace-facets"], queryFn: api.getMarketplaceFacets });
  const listingsQuery = useQuery({
    queryKey: [
      "marketplace-listings",
      typeFilter,
      categoryFilter,
      subcategoryFilter,
      countryFilter,
      listingSearch,
      listingPage,
    ],
    queryFn: () =>
      api.getMarketplaceListings({
        type: typeFilter || undefined,
        category: categoryFilter || undefined,
        subcategory: subcategoryFilter || undefined,
        country: countryFilter || undefined,
        search: listingSearch || undefined,
        page: listingPage,
        pageSize: 8,
      }),
  });
  const metadataQuery = useQuery({
    queryKey: ["reference-metadata"],
    queryFn: () => api.getReferenceMetadata(),
  });
  const rolesQuery = useQuery({ queryKey: ["roles"], queryFn: api.getRoles });
  const countriesQuery = useQuery({
    queryKey: ["countries-all"],
    queryFn: () => api.getCountries({ page: 1, pageSize: 300 }),
  });
  const companiesQuery = useQuery({ queryKey: ["companies"], queryFn: () => api.getCompanies() });
  const rfqsQuery = useQuery({
    queryKey: ["rfqs", hsCode, actorOrg],
    queryFn: () => api.getRfqs(),
    enabled: isAuthenticated,
  });

  const activeRfqId = selectedRfqId || rfqsQuery.data?.[0]?.id || "";
  const quotesQuery = useQuery({
    queryKey: ["rfq-quotes", activeRfqId],
    queryFn: () => api.getRfqQuotes(activeRfqId),
    enabled: Boolean(activeRfqId),
  });
  const matchesQuery = useQuery({
    queryKey: ["rfq-matches", activeRfqId],
    queryFn: () => api.getRfqMatches(activeRfqId),
    enabled: Boolean(activeRfqId),
  });

  const fxRates = fxQuery.data?.rates ?? { USD: 1 };
  const activeOrgId = actorOrg.split("|")[0] || "comp_in_kovai_motors";

  const countryOptions = useMemo<SelectOption[]>(
    () =>
      (countriesQuery.data?.items ?? []).map((c) => ({
        value: c.iso2,
        label: c.name,
        group: c.region,
        prefix: c.flag_emoji,
        sublabel: c.iso2,
      })),
    [countriesQuery.data]
  );

  const facetCountryOptions = useMemo<SelectOption[]>(
    () => [
      { value: "", label: "All countries", group: "Scope" },
      ...(facetsQuery.data?.countries ?? []).map((c) => ({
        value: c.iso2,
        label: `${c.iso2} (${c.count} listings)`,
      })),
    ],
    [facetsQuery.data?.countries]
  );

  const incotermOptions = useMemo<SelectOption[]>(
    () => (metadataQuery.data?.incoterms ?? []).map((i) => ({ value: i.code, label: i.code })),
    [metadataQuery.data?.incoterms]
  );

  const categoryOptions = useMemo<SelectOption[]>(
    () => (metadataQuery.data?.marketplace_categories ?? []).map((c) => ({ value: c.id, label: c.label })),
    [metadataQuery.data?.marketplace_categories]
  );

  const roleOptions = useMemo<SelectOption[]>(
    () => (rolesQuery.data ?? []).map((r) => ({ value: r.id, label: r.label })),
    [rolesQuery.data]
  );

  const categoryLabels = useMemo(() => {
    const map: Record<string, string> = {};
    for (const c of metadataQuery.data?.marketplace_categories ?? []) map[c.id] = c.label;
    for (const c of facetsQuery.data?.categories ?? []) map[c.id] = c.label;
    return map;
  }, [metadataQuery.data?.marketplace_categories, facetsQuery.data?.categories]);

  const createListingMutation = useMutation({
    mutationFn: api.createMarketplaceListing,
    onMutate: () => setListingErrors({}),
    onSuccess: () => {
      toast({ title: "Marketplace listing published", tone: "success" });
      setCreateModalOpen(false);
      setNewListingTitle("");
      setNewListingDesc("");
      void queryClient.invalidateQueries({ queryKey: ["marketplace-listings"] });
      void queryClient.invalidateQueries({ queryKey: ["marketplace-facets"] });
    },
    onError: (e: Error) => {
      const fields = fieldErrorsOf(e);
      setListingErrors(fields);
      if (Object.keys(fields).length === 0) toast({ title: "Failed to publish", description: e.message, tone: "error" });
    },
  });

  const createRfqMutation = useMutation({
    mutationFn: api.createRfq,
    onMutate: () => setRfqErrors({}),
    onSuccess: (res) => {
      setSelectedRfqId(res.id);
      setNewRfqTitle("");
      toast({ title: `Created RFQ ${res.title}`, tone: "success" });
      void queryClient.invalidateQueries({ queryKey: ["rfqs"] });
    },
    onError: (e: Error) => {
      const fields = fieldErrorsOf(e);
      setRfqErrors(fields);
      if (Object.keys(fields).length === 0) toast({ title: "Failed to create RFQ", description: e.message, tone: "error" });
    },
  });

  const submitQuoteMutation = useMutation({
    mutationFn: api.submitQuote,
    onSuccess: () => {
      toast({
        title: "Confidential quotation submitted",
        description: "Floor price stored securely and never returned to buyers.",
        tone: "success",
      });
      void queryClient.invalidateQueries({ queryKey: ["rfq-quotes", activeRfqId] });
    },
    onError: (e: Error) => toast({ title: "Quote rejected", description: e.message, tone: "error" }),
  });

  const acceptQuoteMutation = useMutation({
    mutationFn: (quoteId: string) => api.acceptQuotation(quoteId),
    onSuccess: (res) => {
      toast({
        title: `Accepted quote & issued PO ${res.order_id}`,
        description: `Contract total ${formatMoney(res.total_contract_value_usd, currency, fxRates)} · Check Orders tab`,
        tone: "success",
      });
      void queryClient.invalidateQueries({ queryKey: ["rfqs"] });
      void queryClient.invalidateQueries({ queryKey: ["rfq-quotes", activeRfqId] });
      void queryClient.invalidateQueries({ queryKey: ["orders"] });
      void queryClient.invalidateQueries({ queryKey: ["health"] });
    },
    onError: (e: Error) => toast({ title: "Cannot award quote", description: e.message, tone: "error" }),
  });

  const negotiationMutation = useMutation({
    mutationFn: api.analyzeNegotiation,
    onError: (e: Error) => toast({ title: "Negotiation analysis failed", description: e.message, tone: "error" }),
  });

  const registerCompMutation = useMutation({
    mutationFn: api.registerCompany,
    onSuccess: (c) => {
      setCompName("");
      setCompErrors({});
      toast({ title: `Registered ${c.name}`, description: `KYB: ${c.verification_status}`, tone: "success" });
      void queryClient.invalidateQueries({ queryKey: ["companies"] });
      void queryClient.invalidateQueries({ queryKey: ["organizations"] });
    },
    onError: (e: Error) => {
      setCompErrors(fieldErrorsOf(e));
      toast({ title: "Registration error", description: e.message, tone: "error" });
    },
  });

  const verifyCompMutation = useMutation({
    mutationFn: api.verifyCompany,
    onSuccess: () => {
      toast({ title: "Company KYB verified", tone: "success" });
      void queryClient.invalidateQueries({ queryKey: ["companies"] });
    },
    onError: (e: Error) => toast({ title: "Verification error", description: e.message, tone: "error" }),
  });

  const facets = facetsQuery.data;
  const listings = listingsQuery.data?.items ?? [];
  const listingTotalPages = listingsQuery.data?.totalPages ?? 1;
  const listingCurrentPage = listingsQuery.data?.page ?? listingPage;
  const listingTotal = listingsQuery.data?.total ?? 0;

  return (
    <div className="space-y-6">
      {/* Tabs + Actions */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs
          value={section}
          onChange={setSection}
          tabs={[
            { id: "listings", label: "Global offerings & demands", count: facets?.total ?? 0 },
            { id: "rfqs", label: "RFQs & matching", count: rfqsQuery.data?.length ?? 0 },
            { id: "directory", label: "KYB company directory", count: companiesQuery.data?.length ?? 0 },
          ]}
        />

        <div className="flex flex-wrap items-center gap-2">
          {listings.length > 0 && section === "listings" && (
            <>
              <Button
                size="sm"
                variant="secondary"
                onClick={() =>
                  void triggerServerExport({
                    format: "csv",
                    title: "TradeBridge Marketplace Listings",
                    rows: listings.map((l) => ({
                      title: l.title,
                      type: l.listing_type,
                      category: l.category,
                      price_usd: l.price_usd,
                      unit: l.unit,
                      origin: l.origin_iso2,
                      company: l.company_name,
                    })),
                  })
                }
              >
                <Download className="h-3.5 w-3.5" />
                CSV
              </Button>
              <Button
                size="sm"
                variant="secondary"
                onClick={() =>
                  void triggerServerExport({
                    format: "xlsx",
                    title: "TradeBridge Marketplace Listings",
                    rows: listings.map((l) => ({
                      title: l.title,
                      type: l.listing_type,
                      category: l.category,
                      price_usd: l.price_usd,
                      unit: l.unit,
                      origin: l.origin_iso2,
                      company: l.company_name,
                    })),
                  })
                }
              >
                <Download className="h-3.5 w-3.5" />
                XLSX
              </Button>
            </>
          )}
          {section === "listings" && (
            <Button size="sm" variant="primary" onClick={() => setCreateModalOpen(true)}>
              <Plus className="h-3.5 w-3.5" />
              Post global listing
            </Button>
          )}
        </div>
      </div>

      {/* Create Listing Modal */}
      <Modal
        open={createModalOpen}
        onClose={() => setCreateModalOpen(false)}
        title="Publish global listing"
        subtitle="Physical goods, digital exports, B2B services, or specialized IP/contract trade"
      >
        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
          <InputField label="Listing title" error={listingErrors.title}>
            <input
              value={newListingTitle}
              onChange={(e) => setNewListingTitle(e.target.value)}
              placeholder="e.g. Cloud ERP localization for UK importers"
              className={inputClass}
            />
          </InputField>
          <InputField label="Listing type">
            <SelectCombobox
              searchable={false}
              options={[
                { value: "offer", label: "Offer (export / supply)" },
                { value: "demand", label: "Demand (buyer / procurement)" },
              ]}
              value={newListingType}
              onChange={(v) => setNewListingType(v as "offer" | "demand")}
            />
          </InputField>
          <InputField label="Top category">
            <SelectCombobox
              searchable={false}
              options={categoryOptions}
              value={newListingCat}
              onChange={(v) => setNewListingCat(v as ListingCategoryId)}
            />
          </InputField>
          <InputField label="Subcategory tag" error={listingErrors.subcategory}>
            <input
              value={newListingSubcat}
              onChange={(e) => setNewListingSubcat(e.target.value)}
              placeholder="saas, industrial, logistics…"
              className={inputClass}
            />
          </InputField>
          <InputField label="Reference price (USD)" error={listingErrors.price_usd}>
            <input
              type="number"
              min="0"
              step="any"
              value={newListingPrice}
              onChange={(e) => setNewListingPrice(Number(e.target.value) || 0)}
              className={`${inputClass} num`}
            />
          </InputField>
          <InputField label="Pricing unit" error={listingErrors.unit}>
            <input
              value={newListingUnit}
              onChange={(e) => setNewListingUnit(e.target.value)}
              placeholder="unit / seat / contract"
              className={inputClass}
            />
          </InputField>
          <InputField label="Target buyer countries (ISO2)" error={listingErrors.buyer_countries}>
            <input
              value={newListingBuyers}
              onChange={(e) => setNewListingBuyers(e.target.value)}
              placeholder="US, GB, DE"
              className={inputClass}
            />
          </InputField>
          <InputField label="Description" error={listingErrors.description}>
            <input
              value={newListingDesc}
              onChange={(e) => setNewListingDesc(e.target.value)}
              placeholder="Scope, delivery, compliance standards"
              className={inputClass}
            />
          </InputField>
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setCreateModalOpen(false)}>
            Cancel
          </Button>
          <Button
            variant="primary"
            loading={createListingMutation.isPending}
            disabled={!newListingTitle.trim()}
            onClick={() =>
              createListingMutation.mutate({
                company_id: activeOrgId === "platform_admin" ? "comp_in_kovai_motors" : activeOrgId,
                listing_type: newListingType,
                category: newListingCat,
                subcategory: newListingSubcat || "general",
                title: newListingTitle,
                description: newListingDesc || newListingTitle,
                hs_code: newListingCat === "physical_goods" ? hsCode : null,
                price_usd: newListingPrice,
                currency: "USD",
                unit: newListingUnit,
                buyer_countries: newListingBuyers
                  .split(",")
                  .map((s) => s.trim().toUpperCase())
                  .filter(Boolean),
                certifications: [],
              })
            }
          >
            Publish listing
          </Button>
        </div>
      </Modal>

      {/* SECTION 1: Cross-Category Marketplace with Sticky Left Filter Rail */}
      {section === "listings" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <aside className="lg:col-span-3 lg:sticky lg:top-20 lg:self-start">
            <div className="rounded-[14px] border border-[var(--line)] bg-[var(--surface)] p-4 shadow-[var(--shadow)] space-y-5">
              <div>
                <h3 className="font-serif text-[15px] font-semibold text-[var(--ink)]">
                  Filter marketplace
                </h3>
                <div className="mt-2.5">
                  <SearchInput
                    value={listingSearch}
                    onChange={(v) => {
                      setListingSearch(v);
                      setListingPage(1);
                    }}
                    placeholder="Keyword or HS code…"
                    enableShortcut={false}
                    storageKey="tb_mkt_searches"
                  />
                </div>
              </div>

              <div>
                <div className="mb-2 text-[12px] font-semibold text-[var(--muted)]">Category</div>
                <div className="space-y-1">
                  <button
                    type="button"
                    onClick={() => {
                      setCategoryFilter("");
                      setSubcategoryFilter("");
                      setListingPage(1);
                    }}
                    className={`flex w-full items-center justify-between rounded-lg px-3 py-1.5 text-[12.5px] transition ${
                      !categoryFilter
                        ? "bg-[var(--brand-soft)] font-semibold text-[var(--brand)]"
                        : "text-[var(--ink)] hover:bg-[var(--surface-2)]"
                    }`}
                  >
                    <span>All categories</span>
                    <span className="num text-[11.5px]">{facets?.total ?? 0}</span>
                  </button>
                  {(facets?.categories ?? []).map((cat) => (
                    <button
                      key={cat.id}
                      type="button"
                      onClick={() => {
                        setCategoryFilter(cat.id);
                        setSubcategoryFilter("");
                        setListingPage(1);
                      }}
                      className={`flex w-full items-center justify-between rounded-lg px-3 py-1.5 text-[12.5px] transition ${
                        categoryFilter === cat.id
                          ? "bg-[var(--brand-soft)] font-semibold text-[var(--brand)]"
                          : "text-[var(--ink)] hover:bg-[var(--surface-2)]"
                      }`}
                    >
                      <span>{cat.label}</span>
                      <span className="num text-[11.5px]">{cat.count}</span>
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <div className="mb-2 text-[12px] font-semibold text-[var(--muted)]">Listing direction</div>
                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() => {
                      setTypeFilter("");
                      setListingPage(1);
                    }}
                    className={`rounded-full border px-3 py-1 text-[11.5px] ${
                      !typeFilter
                        ? "border-[var(--brand)] bg-[var(--brand-soft)] font-semibold text-[var(--brand)]"
                        : "border-[var(--line)] bg-[var(--surface)] text-[var(--muted)]"
                    }`}
                  >
                    All
                  </button>
                  {(facets?.types ?? []).map((t) => (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => {
                        setTypeFilter(t.id);
                        setListingPage(1);
                      }}
                      className={`rounded-full border px-3 py-1 text-[11.5px] capitalize ${
                        typeFilter === t.id
                          ? "border-[var(--brand)] bg-[var(--brand-soft)] font-semibold text-[var(--brand)]"
                          : "border-[var(--line)] bg-[var(--surface)] text-[var(--muted)]"
                      }`}
                    >
                      {t.id} ({t.count})
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <div className="mb-2 text-[12px] font-semibold text-[var(--muted)]">Origin or buyer country</div>
                <SelectCombobox
                  options={facetCountryOptions}
                  value={countryFilter}
                  onChange={(v) => {
                    setCountryFilter(v);
                    setListingPage(1);
                  }}
                  placeholder="All countries"
                />
              </div>

              {(facets?.subcategories?.length ?? 0) > 0 && (
                <div>
                  <div className="mb-2 text-[12px] font-semibold text-[var(--muted)]">Specialties</div>
                  <div className="flex flex-wrap gap-1.5">
                    {facets!.subcategories.slice(0, 12).map((sub) => (
                      <button
                        key={sub.id}
                        type="button"
                        onClick={() => {
                          setSubcategoryFilter((prev) => (prev === sub.id ? "" : sub.id));
                          setListingPage(1);
                        }}
                        className={`rounded-full border px-2.5 py-0.5 text-[11px] ${
                          subcategoryFilter === sub.id
                            ? "border-[var(--brand)] bg-[var(--brand)] text-white"
                            : "border-[var(--line)] bg-[var(--surface-2)] text-[var(--muted)] hover:text-[var(--ink)]"
                        }`}
                      >
                        {sub.id.replace(/_/g, " ")} ({sub.count})
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </aside>

          <div className="lg:col-span-9 space-y-4">
            {listingsQuery.isError && (
              <div className="flex items-center justify-between rounded-xl border border-[#D6564A]/35 bg-[#D6564A]/10 px-4 py-3 text-[13px] text-[#B83B30]">
                <span>Failed to load marketplace listings: {(listingsQuery.error as Error).message}</span>
                <Button size="sm" onClick={() => void listingsQuery.refetch()}>
                  Retry
                </Button>
              </div>
            )}

            {listingsQuery.isLoading ? (
              <SkeletonRows rows={6} />
            ) : listings.length === 0 ? (
              <EmptyState
                title="No listings match these filters"
                description="Clear one of the sticky rail filters or publish a new offering or demand."
                action={
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      setCategoryFilter("");
                      setSubcategoryFilter("");
                      setTypeFilter("");
                      setCountryFilter("");
                      setListingSearch("");
                    }}
                  >
                    Clear all filters
                  </Button>
                }
              />
            ) : (
              <>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  {listings.map((item) => (
                    <div key={item.id} className="stat-card flex flex-col justify-between p-4">
                      <div>
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge tone={item.listing_type === "offer" ? "blue" : "warning"}>
                              <Tags className="h-3 w-3" />
                              {item.listing_type === "offer" ? "Export offer" : "Buyer demand"}
                            </Badge>
                            <Badge tone="neutral">
                              {categoryLabels[item.category] ?? item.category}
                            </Badge>
                          </div>
                          <span className="text-[11px] uppercase tracking-wide text-[var(--muted)]">
                            {item.subcategory.replace(/_/g, " ")}
                          </span>
                        </div>

                        <h3 className="mt-2.5 font-serif text-[16px] font-semibold text-[var(--ink)]">
                          {item.title}
                          {item.is_demo && (
                            <span className="ml-2 align-middle">
                              <Badge tone="warning">Demo listing · fictional</Badge>
                            </span>
                          )}
                        </h3>
                        <p className="mt-1 text-[12.5px] leading-5 text-[var(--muted)]">
                          {item.description}
                        </p>
                      </div>

                      <div className="mt-4 space-y-2 border-t border-[var(--line)] pt-3">
                        <div className="flex items-baseline justify-between">
                          <div className="num font-serif text-[20px] font-semibold text-[var(--brand)]">
                            {formatMoney(item.price_usd, currency, fxRates)}{" "}
                            <span className="font-sans text-[11.5px] font-normal text-[var(--muted)]">
                              / {item.unit}
                            </span>
                          </div>
                          {item.hs_code && (
                            <span className="num rounded bg-[var(--surface-2)] px-2 py-0.5 text-[11px] font-medium text-[var(--ink)]">
                              HS {item.hs_code}
                            </span>
                          )}
                        </div>

                        <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
                          <button
                            type="button"
                            onClick={() => openCountryDrawer(item.origin_iso2)}
                            className="inline-flex items-center gap-1 font-medium text-[var(--ink)] hover:text-[var(--brand)] hover:underline"
                          >
                            <span>{item.origin_flag}</span>
                            <span>{item.company_name}</span>
                            <span className="text-[var(--muted)]">({item.origin_iso2})</span>
                          </button>

                          <div className="flex flex-wrap items-center gap-1">
                            <Globe2 className="h-3 w-3 text-[var(--muted)]" />
                            {item.buyer_countries.map((b) => (
                              <button
                                key={b}
                                type="button"
                                onClick={() => openCountryDrawer(b)}
                                className="rounded-full bg-[var(--surface-2)] px-2 py-0.5 text-[11px] font-medium text-[var(--brand)] hover:bg-[var(--brand-soft)]"
                              >
                                {b}
                              </button>
                            ))}
                          </div>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 rounded-[14px] border border-[var(--line)] bg-[var(--surface)] px-4 py-3">
                  <div className="num text-[12.5px] text-[var(--muted)]">
                    Page {listingCurrentPage} of {listingTotalPages} ({listingTotal} listings)
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      disabled={listingCurrentPage <= 1}
                      onClick={() => setListingPage((p) => Math.max(1, p - 1))}
                      className="page-btn disabled:opacity-40"
                      aria-label="Previous page"
                    >
                      <ChevronLeft className="h-4 w-4" />
                    </button>
                    {Array.from({ length: listingTotalPages }, (_, i) => i + 1).map((pNum) => (
                      <button
                        key={pNum}
                        type="button"
                        aria-current={pNum === listingCurrentPage ? "page" : undefined}
                        onClick={() => setListingPage(pNum)}
                        className="page-btn num"
                      >
                        {pNum}
                      </button>
                    ))}
                    <button
                      type="button"
                      disabled={listingCurrentPage >= listingTotalPages}
                      onClick={() => setListingPage((p) => Math.min(listingTotalPages, p + 1))}
                      className="page-btn disabled:opacity-40"
                      aria-label="Next page"
                    >
                      <ChevronRight className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* SECTION 2: RFQs, Matching & Quotations */}
      {section === "rfqs" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="lg:col-span-5 space-y-5">
            <Panel title="Active RFQs" subtitle="Select an RFQ to inspect weighted supplier matches & quotations">
              {rfqsQuery.isLoading ? (
                <SkeletonRows rows={3} />
              ) : (
                <div className="space-y-2.5">
                  {(rfqsQuery.data ?? []).map((r) => (
                    <button
                      key={r.id}
                      type="button"
                      onClick={() => setSelectedRfqId(r.id)}
                      className={`w-full rounded-xl border p-3.5 text-left transition ${
                        activeRfqId === r.id
                          ? "border-[var(--brand)] bg-[var(--brand-soft)]"
                          : "border-[var(--line)] bg-[var(--surface-2)]/50 hover:bg-[var(--surface)]"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className="font-semibold text-[var(--ink)]">{r.title}</span>
                        <div className="flex items-center gap-1">
                          <Badge tone={r.status === "awarded" ? "positive" : "neutral"}>{r.status}</Badge>
                          <Badge tone="blue">{r.incoterm}</Badge>
                        </div>
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-[12px] text-[var(--muted)]">
                        <span>{r.buyer_name}</span>
                        <span>· Dest {r.destination_iso2}</span>
                        <span className="num">
                          · {r.quantity} units @ {formatMoney(r.target_unit_price_usd, currency, fxRates)}
                        </span>
                      </div>
                    </button>
                  ))}
                </div>
              )}

              <div className="mt-5 border-t border-[var(--line)] pt-4 space-y-3">
                <div className="text-[13px] font-semibold text-[var(--ink)]">Post new buyer RFQ</div>
                <InputField label="Requirement title" error={rfqErrors.title}>
                  <input
                    value={newRfqTitle}
                    onChange={(e) => setNewRfqTitle(e.target.value)}
                    placeholder={`Procurement batch for HS ${hsCode}`}
                    className={inputClass}
                  />
                </InputField>
                <div className="grid grid-cols-3 gap-2">
                  <InputField label="Destination" error={rfqErrors.destination_iso2}>
                    <SelectCombobox options={countryOptions} value={newRfqDest} onChange={setNewRfqDest} />
                  </InputField>
                  <InputField label="Qty" error={rfqErrors.quantity}>
                    <input
                      type="number"
                      min="1"
                      step="1"
                      value={newRfqQty}
                      onChange={(e) => setNewRfqQty(Number(e.target.value) || 1)}
                      className={`${inputClass} num`}
                    />
                  </InputField>
                  <InputField label="Target USD" error={rfqErrors.target_unit_price_usd}>
                    <input
                      type="number"
                      min="0.01"
                      step="any"
                      value={newRfqTarget}
                      onChange={(e) => setNewRfqTarget(Number(e.target.value) || 1)}
                      className={`${inputClass} num`}
                    />
                  </InputField>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <InputField label="Incoterm">
                    <SelectCombobox
                      searchable={false}
                      options={incotermOptions}
                      value={newRfqIncoterm}
                      onChange={(v) => setNewRfqIncoterm(v as IncotermType)}
                    />
                  </InputField>
                  <div className="flex items-end">
                    <Button
                      variant="primary"
                      className="w-full"
                      loading={createRfqMutation.isPending}
                      disabled={!newRfqTitle.trim()}
                      onClick={() =>
                        createRfqMutation.mutate({
                          buyer_company_id:
                            activeOrgId === "platform_admin" ? "comp_gb_midlands_eng" : activeOrgId,
                          hs_code: hsCode,
                          title: newRfqTitle,
                          destination_iso2: newRfqDest,
                          quantity: newRfqQty,
                          target_unit_price_usd: newRfqTarget,
                          incoterm: newRfqIncoterm,
                          required_certifications: [],
                        })
                      }
                    >
                      Create RFQ
                    </Button>
                  </div>
                </div>
              </div>
            </Panel>
          </div>

          <div className="lg:col-span-7 space-y-5">
            <Panel title="Weighted supplier matching" subtitle="Ranked by landed cost, capacity, certifications & risk">
              {matchesQuery.isLoading ? (
                <SkeletonRows rows={3} />
              ) : (matchesQuery.data ?? []).length === 0 ? (
                <EmptyState title="No matched suppliers yet" description="Register verified suppliers for this HS code or pick another RFQ." />
              ) : (
                <div className="space-y-2.5">
                  {(matchesQuery.data ?? []).map((m) => (
                    <div
                      key={m.supplier_id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 px-4 py-3"
                    >
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-[var(--ink)]">{m.supplier_name}</span>
                          <Badge tone={m.verification_status === "verified_kyb" ? "positive" : "warning"}>
                            {m.verification_status}
                          </Badge>
                        </div>
                        <div className="num mt-0.5 text-[12px] text-[var(--muted)]">
                          Est. unit {formatMoney(m.estimated_unit_price_usd, currency, fxRates)} · Landed{" "}
                          {formatMoney(m.estimated_landed_cost_usd, currency, fxRates)} · {m.lead_time_days}d lead
                        </div>
                      </div>
                      <div className="num text-right">
                        <div className="font-serif text-[20px] font-semibold text-[var(--brand)]">
                          {m.match_score.toFixed(1)}
                        </div>
                        <div className="text-[11px] text-[var(--muted)]">match score</div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Panel>

            <Panel title="Confidential quotations & ZOPA negotiation desk">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <div className="space-y-2.5">
                  <div className="text-[13px] font-semibold text-[var(--ink)]">Submit quotation</div>
                  <InputField label="Quoted unit price (USD)">
                    <input
                      type="number"
                      min="0.01"
                      step="any"
                      value={quotePrice}
                      onChange={(e) => setQuotePrice(Number(e.target.value) || 1)}
                      className={`${inputClass} num`}
                    />
                  </InputField>
                  <InputField label="Confidential seller floor (USD — never leaked)">
                    <input
                      type="number"
                      min="0.01"
                      step="any"
                      value={quoteFloor}
                      onChange={(e) => setQuoteFloor(Number(e.target.value) || 1)}
                      className={`${inputClass} num`}
                    />
                  </InputField>
                  <div className="grid grid-cols-2 gap-2">
                    <InputField label="Lead days">
                      <input
                        type="number"
                        min="1"
                        step="1"
                        value={quoteLeadDays}
                        onChange={(e) => setQuoteLeadDays(Number(e.target.value) || 1)}
                        className={`${inputClass} num`}
                      />
                    </InputField>
                    <InputField label="Notes">
                      <input value={quoteNotes} onChange={(e) => setQuoteNotes(e.target.value)} className={inputClass} />
                    </InputField>
                  </div>
                  <Button
                    variant="primary"
                    loading={submitQuoteMutation.isPending}
                    disabled={!activeRfqId}
                    onClick={() =>
                      submitQuoteMutation.mutate({
                        rfq_id: activeRfqId,
                        supplier_company_id:
                          activeOrgId === "platform_admin" ? "comp_in_kovai_motors" : activeOrgId,
                        quoted_unit_price_usd: quotePrice,
                        confidential_floor_price_usd: quoteFloor,
                        incoterm: newRfqIncoterm,
                        lead_time_days: quoteLeadDays,
                        notes: quoteNotes,
                      })
                    }
                  >
                    Submit confidential quote
                  </Button>
                </div>

                <div className="space-y-2.5">
                  <div className="text-[13px] font-semibold text-[var(--ink)]">ZOPA negotiation analyzer</div>
                  <div className="grid grid-cols-3 gap-2">
                    <InputField label="Dest">
                      <SelectCombobox options={countryOptions} value={negDestIso} onChange={setNegDestIso} />
                    </InputField>
                    <InputField label="Seller USD">
                      <input
                        type="number"
                        min="0.01"
                        step="any"
                        value={negSellerQuote}
                        onChange={(e) => setNegSellerQuote(Number(e.target.value) || 1)}
                        className={`${inputClass} num`}
                      />
                    </InputField>
                    <InputField label="Buyer USD">
                      <input
                        type="number"
                        min="0.01"
                        step="any"
                        value={negBuyerTarget}
                        onChange={(e) => setNegBuyerTarget(Number(e.target.value) || 1)}
                        className={`${inputClass} num`}
                      />
                    </InputField>
                  </div>
                  <Button
                    variant="secondary"
                    loading={negotiationMutation.isPending}
                    onClick={() =>
                      negotiationMutation.mutate({
                        hs_code: hsCode,
                        destination_iso2: negDestIso,
                        seller_quoted_unit_price_usd: negSellerQuote,
                        buyer_target_unit_price_usd: negBuyerTarget,
                      })
                    }
                  >
                    Evaluate counteroffer zone
                  </Button>

                  {negotiationMutation.data && (
                    <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-3 text-[12px]">
                      <div className="font-semibold text-[var(--brand)]">
                        Suggested counteroffer:{" "}
                        {formatMoney(negotiationMutation.data.suggested_counteroffer_usd, currency, fxRates)}
                      </div>
                      <div className="mt-1 text-[var(--muted)]">{negotiationMutation.data.guidance}</div>
                    </div>
                  )}
                </div>
              </div>

              {(quotesQuery.data?.length ?? 0) > 0 && (
                <div className="mt-4 border-t border-[var(--line)] pt-3">
                  <div className="mb-2 text-[12px] font-semibold text-[var(--muted)]">
                    Submitted quotations (public fields only)
                  </div>
                  <div className="space-y-2">
                    {quotesQuery.data!.map((q) => (
                      <div
                        key={q.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-[var(--surface-2)]/60 px-3 py-2 text-[12.5px]"
                      >
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="font-medium text-[var(--ink)]">{q.supplier_name}</span>
                            <Badge
                              tone={
                                q.status === "accepted"
                                  ? "positive"
                                  : q.status === "not_selected"
                                  ? "neutral"
                                  : "blue"
                              }
                            >
                              {q.status.replace(/_/g, " ")}
                            </Badge>
                          </div>
                          {q.notes && <div className="text-[11px] text-[var(--muted)]">{q.notes}</div>}
                        </div>
                        <div className="flex items-center gap-2.5">
                          <span className="num font-semibold text-[var(--brand)]">
                            {formatMoney(q.quoted_unit_price_usd, currency, fxRates)} ({q.incoterm}, {q.lead_time_days}d){q.valid_until ? ` · valid to ${q.valid_until.slice(0, 10)}` : ""}
                          </span>
                          {q.status !== "accepted" && q.status !== "not_selected" && (
                            <Button
                              size="sm"
                              variant="primary"
                              loading={acceptQuoteMutation.isPending}
                              onClick={() => acceptQuoteMutation.mutate(q.id)}
                            >
                              Accept &amp; Issue PO
                            </Button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </Panel>
          </div>
        </div>
      )}

      {/* SECTION 3: Verified KYB Directory */}
      {section === "directory" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="lg:col-span-4">
            <Panel title="Onboard trading organization" subtitle="DPDP consent + IEC / corporate registry check">
              <div className="space-y-3">
                <InputField label="Company legal name" error={compErrors.name}>
                  <input
                    value={compName}
                    onChange={(e) => { setCompErrors({}); setCompName(e.target.value); }}
                    placeholder="e.g. Bharat Precision Exports Pvt Ltd"
                    className={inputClass}
                  />
                </InputField>
                <div className="grid grid-cols-2 gap-2">
                  <InputField label="Jurisdiction">
                    <SelectCombobox options={countryOptions} value={compIso2} onChange={setCompIso2} />
                  </InputField>
                  <InputField label="Organization role">
                    <SelectCombobox searchable={false} options={roleOptions} value={compRole} onChange={setCompRole} />
                  </InputField>
                </div>
                <InputField label="IEC / National Registry ID" error={compErrors.iec_or_reg_id}>
                  <input
                    value={compIec}
                    onChange={(e) => { setCompErrors({}); setCompIec(e.target.value); }}
                    placeholder="e.g. IEC05298812"
                    className={inputClass}
                  />
                </InputField>
                <InputField label="GSTIN / Tax ID" error={compErrors.gstin_or_tax_id}>
                  <input
                    value={compGst}
                    onChange={(e) => { setCompErrors({}); setCompGst(e.target.value); }}
                    placeholder="e.g. 33AABCU9603R1ZM"
                    className={inputClass}
                  />
                </InputField>
                <label className="flex items-center gap-2 text-[12px] text-[var(--ink)]">
                  <input
                    type="checkbox"
                    checked={compConsent}
                    onChange={(e) => setCompConsent(e.target.checked)}
                    className="h-4 w-4 accent-[var(--brand)]"
                  />
                  DPDP Act consent verified for B2B directory publishing
                </label>
                {compErrors.dpdp_consent_verified && (
                  <p role="alert" className="text-[11.5px] text-[#B83B30]">
                    {compErrors.dpdp_consent_verified}
                  </p>
                )}
                <Button
                  variant="primary"
                  className="w-full"
                  loading={registerCompMutation.isPending}
                  disabled={!compName.trim()}
                  onClick={() =>
                    registerCompMutation.mutate({
                      name: compName,
                      country_iso2: compIso2,
                      role: compRole as "exporter" | "importer" | "distributor" | "hybrid" | "institutional",
                      business_type: "manufacturer_exporter",
                      hs_codes: [hsCode],
                      certifications: ["ISO 9001"],
                      iec_or_reg_id: compIec,
                      gstin_or_tax_id: compGst,
                      dpdp_consent_verified: compConsent,
                    })
                  }
                >
                  Register organization
                </Button>
              </div>
            </Panel>
          </div>

          <div className="lg:col-span-8">
            <Panel title="Verified counterparties" subtitle="Registered buyers, exporters & logistics partners">
              {companiesQuery.isLoading ? (
                <SkeletonRows rows={4} />
              ) : (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {(companiesQuery.data ?? []).map((c) => (
                    <div key={c.id} className="stat-card p-4">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="font-semibold text-[var(--ink)]">{c.name}</div>
                          <button
                            type="button"
                            onClick={() => openCountryDrawer(c.country_iso2)}
                            className="text-[12px] text-[var(--brand)] hover:underline"
                          >
                            {c.country_iso2} · {c.role} · {c.business_type}
                          </button>
                        </div>
                        <div className="flex flex-col items-end gap-1">
                          <Badge tone={c.verification_status === "verified_kyb" ? "positive" : "warning"}>
                            <ShieldCheck className="h-3 w-3" />
                            {c.verification_status}
                          </Badge>
                          {c.data_provenance?.startsWith("DEMO") && <Badge tone="warning">Demo company</Badge>}
                        </div>
                      </div>
                      <div className="mt-2.5 flex flex-wrap gap-1">
                        {c.certifications.map((cert) => (
                          <span
                            key={cert}
                            className="rounded-full bg-[var(--surface-2)] px-2 py-0.5 text-[11px] text-[var(--muted)]"
                          >
                            {cert}
                          </span>
                        ))}
                      </div>
                      <div className="mt-3 flex items-center justify-between text-[11.5px] text-[var(--muted)]">
                        <span className="num">{c.risk_score != null && `Risk score ${c.risk_score} · `}{c.lead_time_days}d lead</span>
                        {c.verification_status !== "verified_kyb" && (
                          <Button size="sm" variant="ghost" onClick={() => verifyCompMutation.mutate(c.id)}>
                            Approve KYB
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Panel>
          </div>
        </div>
      )}
    </div>
  );
}
