"use client";

import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { EChartBox } from "@/components/EChartBox";
import { useWorkspace } from "@/components/Providers";
import {
  Badge,
  Button,
  EmptyState,
  FormDialog,
  InputField,
  Panel,
  SelectCombobox,
  SelectOption,
  SkeletonRows,
  inputClass,
  useToast,
} from "@/components/ui";
import { api, fieldErrorsOf } from "@/lib/api";
import { triggerServerExport } from "@/lib/export";
import { formatMoney, formatProvenance } from "@/lib/format";
import type { IncotermType } from "@/lib/types";
import { ChevronLeft, ChevronRight, Download, FileText, Plus, ShieldCheck, Upload } from "lucide-react";

const ORDER_STAGES = [
  { key: "po_issued", label: "PO issued" },
  { key: "coo_in_progress", label: "CoO & customs" },
  { key: "shipped", label: "In transit" },
  { key: "completed", label: "Delivered" },
];

export function OrdersTab() {
  const { hsCode, originCountry, currency, actorOrg, openCountryDrawer, isAuthenticated } = useWorkspace();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [page, setPage] = useState(1);

  const [destIso, setDestIso] = useState("GB");
  const [qty, setQty] = useState(300);
  const [unitPrice, setUnitPrice] = useState(62);
  const [incoterm, setIncoterm] = useState<IncotermType>("CIF");
  const [paymentTerms, setPaymentTerms] = useState("LC_60_DAYS");

  const [freightMode, setFreightMode] = useState<"SEA_FCL" | "SEA_LCL" | "AIR">("SEA_FCL");
  const [freightWeightKg, setFreightWeightKg] = useState(2500);
  const [riskMethod, setRiskMethod] = useState<"LC" | "TT_ADVANCE" | "OPEN_ACCOUNT" | "CAD">("LC");
  const [riskAmountUsd, setRiskAmountUsd] = useState(45000);

  const fxQuery = useQuery({ queryKey: ["fx-rates"], queryFn: () => api.getFxRates() });
  const metadataQuery = useQuery({
    queryKey: ["reference-metadata"],
    queryFn: () => api.getReferenceMetadata(),
  });
  const countriesQuery = useQuery({
    queryKey: ["countries-all"],
    queryFn: () => api.getCountries({ page: 1, pageSize: 300 }),
  });
  const companiesQuery = useQuery({ queryKey: ["companies"], queryFn: () => api.getCompanies() });

  const ordersQuery = useQuery({
    queryKey: ["orders", page, currency, actorOrg],
    queryFn: () => api.listOrders({ page, pageSize: 8, currency }),
    enabled: isAuthenticated,
  });

  const freightQuery = useQuery({
    queryKey: ["freight-quote", originCountry, destIso, freightWeightKg, freightMode],
    queryFn: () =>
      api.estimateFreight({
        origin_country: originCountry,
        destination_country: destIso,
        total_weight_kg: Math.max(10, freightWeightKg),
        mode: freightMode,
      }),
  });

  const riskQuery = useQuery({
    queryKey: ["risk-assess", destIso, riskAmountUsd, riskMethod],
    queryFn: () =>
      api.assessRisk({
        destination_country: destIso,
        transaction_value_usd: Math.max(100, riskAmountUsd),
        payment_method: riskMethod,
      }),
  });

  const [orderErrors, setOrderErrors] = useState<Record<string, string>>({});
  const createOrderMutation = useMutation({
    mutationFn: api.createOrder,
    onMutate: () => setOrderErrors({}),
    onSuccess: (res) => {
      toast({ title: `Purchase Order ${res.id} issued`, tone: "success" });
      void queryClient.invalidateQueries({ queryKey: ["orders"] });
      void queryClient.invalidateQueries({ queryKey: ["health"] });
    },
    onError: (e: Error) => {
      const fields = fieldErrorsOf(e);
      setOrderErrors(fields);
      if (Object.keys(fields).length === 0) toast({ title: "PO error", description: e.message, tone: "error" });
    },
  });

  const updateStatusMutation = useMutation({
    mutationFn: ({
      orderId,
      status,
    }: {
      orderId: string;
      status: "po_issued" | "coo_in_progress" | "shipped" | "completed";
    }) => api.updateOrderStatus(orderId, status),
    onSuccess: (res) => {
      toast({ title: `Order ${res.id} moved to ${res.status.replace(/_/g, " ")}`, tone: "success" });
      void queryClient.invalidateQueries({ queryKey: ["orders"] });
      void queryClient.invalidateQueries({ queryKey: ["health"] });
    },
    onError: (e: Error) => toast({ title: "Status update blocked", description: e.message, tone: "error" }),
  });

  const exceptionMutation = useMutation({
    mutationFn: ({ orderId, kind, reason }: { orderId: string; kind: "cancel" | "dispute"; reason: string }) =>
      kind === "cancel" ? api.cancelOrder(orderId, reason) : api.disputeOrder(orderId, reason),
    onSuccess: (res) => {
      setDialog(null);
      toast({ title: `Order ${res.id} is now ${res.status}`, tone: "success" });
      void queryClient.invalidateQueries({ queryKey: ["orders"] });
    },
    onError: (e: Error) => toast({ title: "Could not change the order", description: e.message, tone: "error" }),
  });

  type OrderDialog = { kind: "declare" | "confirm" | "cancel" | "dispute"; order: { id: string; total: number; declared: number } };
  const [dialog, setDialog] = useState<OrderDialog | null>(null);

  const paymentMutation = useMutation({
    mutationFn: (v: { orderId: string; kind: "declare" | "confirm"; amount: number; reference?: string }) =>
      v.kind === "declare" ? api.declarePayment(v.orderId, v.amount, v.reference ?? "") : api.confirmPayment(v.orderId, v.amount),
    onSuccess: (res) => {
      setDialog(null);
      toast({ title: `Payment recorded: order ${res.id} is ${res.payment_status.replace(/_/g, " ")}`, tone: "success" });
      void queryClient.invalidateQueries({ queryKey: ["orders"] });
    },
    onError: (e: Error) => toast({ title: "Payment not recorded", description: e.message, tone: "error" }),
  });

  const updateDocMutation = useMutation({
    mutationFn: ({
      orderId,
      document_name,
      status,
    }: {
      orderId: string;
      document_name: string;
      status: "pending" | "draft" | "submitted_dgft" | "ready" | "issued" | "verified";
    }) => api.updateOrderDocument(orderId, document_name, status),
    onSuccess: () => {
      toast({ title: "Document checklist updated", tone: "success" });
      void queryClient.invalidateQueries({ queryKey: ["orders"] });
    },
    onError: (e: Error) => toast({ title: "Document update blocked", description: e.message, tone: "error" }),
  });

  const vaultDocsQuery = useQuery({
    queryKey: ["vault-documents", actorOrg],
    queryFn: () => api.listDocuments({ resource_type: "order" }),
    enabled: isAuthenticated,
  });

  const uploadDocMutation = useMutation({
    mutationFn: api.uploadDocument,
    onSuccess: (res) => {
      toast({
        title: `Uploaded ${res.filename}`,
        description: `SHA-256 ${res.sha256_hex.slice(0, 12)}… · ${(res.size_bytes / 1024).toFixed(1)} KB`,
        tone: "success",
      });
      void queryClient.invalidateQueries({ queryKey: ["vault-documents"] });
      void queryClient.invalidateQueries({ queryKey: ["orders"] });
    },
    onError: (e: Error) => toast({ title: "Upload blocked", description: e.message, tone: "error" }),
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

  const incotermOptions = useMemo<SelectOption[]>(
    () => (metadataQuery.data?.incoterms ?? []).map((i) => ({ value: i.code, label: i.code })),
    [metadataQuery.data?.incoterms]
  );

  const freightOptions = useMemo<SelectOption[]>(
    () => (metadataQuery.data?.freight_modes ?? []).map((m) => ({ value: m.code, label: m.label })),
    [metadataQuery.data?.freight_modes]
  );

  const paymentOptions = useMemo<SelectOption[]>(
    () => (metadataQuery.data?.payment_methods ?? []).map((p) => ({ value: p.code, label: p.label })),
    [metadataQuery.data?.payment_methods]
  );

  const funnelOption = useMemo(() => {
    const funnel = ordersQuery.data?.funnel ?? [];
    return {
      tooltip: { trigger: "item" },
      series: [
        {
          name: "Order pipeline",
          type: "funnel",
          left: "12%",
          width: "76%",
          top: 16,
          bottom: 16,
          label: { show: true, position: "inside", formatter: "{b}: {c}" },
          color: ["#0F766E", "#2C8E85", "#E8A33D", "#2F9E6E"],
          data: funnel.map((f) => ({ name: f.stage, value: f.count })),
        },
      ],
    };
  }, [ordersQuery.data?.funnel]);

  const monthOption = useMemo(() => {
    const rows = ordersQuery.data?.value_by_month ?? [];
    return {
      tooltip: { trigger: "axis" },
      grid: { left: 60, right: 20, top: 20, bottom: 32 },
      xAxis: { type: "category", data: rows.map((r) => r.month) },
      yAxis: { type: "value" },
      series: [
        {
          name: `Contract Value (${currency})`,
          type: "bar",
          barWidth: 28,
          itemStyle: { color: "#0F766E", borderRadius: [6, 6, 0, 0] },
          data: rows.map((r) => r.value),
        },
      ],
    };
  }, [ordersQuery.data?.value_by_month, currency]);

  const orders = ordersQuery.data?.items ?? [];
  const totalPages = ordersQuery.data?.totalPages ?? 1;
  const currentPage = ordersQuery.data?.page ?? page;
  const totalOrders = ordersQuery.data?.total ?? 0;

  return (
    <div className="space-y-6">
      {!isAuthenticated && (
        <div className="rounded-[14px] border border-[var(--line)] bg-[var(--surface-2)] p-4 text-[13px] text-[var(--muted)]">
          Sign in from the profile menu to see your organization&apos;s orders and documents.
        </div>
      )}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {ordersQuery.isLoading && isAuthenticated ? (
          <>
            <Panel title="Order fulfillment funnel"><SkeletonRows rows={4} /></Panel>
            <Panel title="Contract value by month"><SkeletonRows rows={4} /></Panel>
          </>
        ) : (
          <>
            <EChartBox
              title="Order fulfillment funnel"
              subtitle="Live count by execution stage"
              option={funnelOption}
              height={250}
              csvRows={(ordersQuery.data?.funnel ?? []).map((f) => ({ stage: f.stage, count: f.count }))}
              fileBaseName="orders-funnel"
            />
            <EChartBox
              title="Order contract value by month"
              subtitle={`Totals converted in ${currency}`}
              option={monthOption}
              height={250}
              csvRows={(ordersQuery.data?.value_by_month ?? []).map((m) => ({
                month: m.month,
                value: m.value,
                currency,
                count: m.count,
              }))}
              fileBaseName="orders-by-month"
            />
          </>
        )}
      </div>

      <Panel
        title="Purchase orders & trade document execution"
        subtitle="Status timeline and customs clearance checklist per contract"
        actions={
          orders.length > 0 && (
            <div className="flex items-center gap-1.5">
              {(["csv", "xlsx", "pdf"] as const).map((fmt) => (
                <Button
                  key={fmt}
                  size="sm"
                  variant="secondary"
                  onClick={() =>
                    void triggerServerExport({
                      format: fmt,
                      title: "TradeBridge Purchase Orders Ledger",
                      rows: orders.map((o) => ({
                        id: o.id,
                        buyer: o.buyer_name,
                        supplier: o.supplier_name,
                        hs_code: o.hs_code,
                        destination: o.destination_iso2,
                        value_usd: o.total_contract_value_usd,
                        status: o.status,
                      })),
                    })
                  }
                >
                  <Download className="h-3 w-3" />
                  {fmt.toUpperCase()}
                </Button>
              ))}
            </div>
          )
        }
      >
        {ordersQuery.isError && (
          <div className="mb-4 flex items-center justify-between rounded-xl border border-[#D6564A]/35 bg-[#D6564A]/10 px-4 py-3 text-[13px] text-[#B83B30]">
            <span>Failed to load purchase orders: {(ordersQuery.error as Error).message}</span>
            <Button size="sm" onClick={() => void ordersQuery.refetch()}>Retry</Button>
          </div>
        )}

        {ordersQuery.isLoading ? (
          <SkeletonRows rows={4} />
        ) : orders.length === 0 ? (
          <EmptyState
            title="No purchase orders visible for your current tenant"
            description="Issue a new PO below or switch organization in the top workspace selector."
          />
        ) : (
          <div className="space-y-4">
            {orders.map((order) => {
              const activeIdx = Math.max(0, ORDER_STAGES.findIndex((s) => s.key === order.status));
              return (
                <div
                  key={order.id}
                  className="rounded-[14px] border border-[var(--line)] bg-[var(--surface-2)]/45 p-4"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-serif text-[16px] font-semibold text-[var(--ink)]">{order.id}</span>
                        <Badge tone="blue">{order.incoterm}</Badge>
                        <Badge tone="neutral">HS {order.hs_code}</Badge>
                        <button
                          type="button"
                          onClick={() => openCountryDrawer(order.destination_iso2)}
                          className="text-[12px] font-medium text-[var(--brand)] hover:underline"
                        >
                          Dest: {order.destination_iso2}
                        </button>
                      </div>
                      <div className="mt-1 text-[12.5px] text-[var(--muted)]">
                        Buyer: <span className="font-medium text-[var(--ink)]">{order.buyer_name}</span> · Supplier:{" "}
                        <span className="font-medium text-[var(--ink)]">{order.supplier_name}</span> · {order.payment_terms}
                      </div>
                    </div>
                    <div className="num text-right">
                      <div className="font-serif text-[22px] font-semibold text-[var(--brand)]">
                        {formatMoney(order.total_contract_value_usd, currency, fxRates)}
                      </div>
                      <div className="text-[11.5px] text-[var(--muted)]">
                        {order.quantity} units @ {formatMoney(order.agreed_unit_price_usd, currency, fxRates)} · {order.order_month}
                      </div>
                    </div>
                  </div>

                  <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {ORDER_STAGES.map((st, idx) => {
                      const done = idx <= activeIdx;
                      return (
                        <button
                          key={st.key}
                          type="button"
                          disabled={updateStatusMutation.isPending}
                          title={`Set order stage to ${st.label}`}
                          onClick={() =>
                            updateStatusMutation.mutate({
                              orderId: order.id,
                              status: st.key as "po_issued" | "coo_in_progress" | "shipped" | "completed",
                            })
                          }
                          className={`rounded-lg border px-3 py-2 text-left text-[12px] transition hover:border-[var(--brand)] ${
                            done
                              ? "border-[var(--brand)]/40 bg-[var(--brand-soft)] font-semibold text-[var(--brand)]"
                              : "border-[var(--line)] bg-[var(--surface)] text-[var(--muted)]"
                          }`}
                        >
                          <div className="text-[10.5px] opacity-75">Step {idx + 1}</div>
                          <div>{st.label}</div>
                        </button>
                      );
                    })}
                  </div>

                  {(order.status === "cancelled" || order.status === "disputed") && (
                    <div className="mt-3 rounded-lg border border-[#D6564A]/35 bg-[#D6564A]/10 px-3 py-2 text-[12px] text-[#B83B30]">
                      This order is {order.status}. {order.status === "disputed" ? "It is frozen until a TradeBridge reviewer resolves it." : "No further steps are possible."}
                    </div>
                  )}
                  {order.status !== "cancelled" && (
                    <div className="mt-3 flex flex-wrap items-center gap-2 text-[12px]">
                      <Badge tone={order.payment_status === "paid" ? "positive" : order.payment_status === "unpaid" ? "neutral" : "blue"}>
                        Payment: {(order.payment_status ?? "unpaid").replace(/_/g, " ")}
                      </Badge>
                      {(order.payment_declared_usd ?? 0) > 0 && (
                        <span className="text-[var(--muted)]">
                          declared ${order.payment_declared_usd?.toLocaleString()} · received ${(order.payment_received_usd ?? 0).toLocaleString()} of ${order.total_contract_value_usd.toLocaleString()}
                        </span>
                      )}
                      {order.buyer_company_id === activeOrgId && order.payment_status !== "paid" && order.status !== "disputed" && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => setDialog({ kind: "declare", order: { id: order.id, total: order.total_contract_value_usd, declared: order.payment_declared_usd ?? 0 } })}
                        >
                          Declare payment sent
                        </Button>
                      )}
                      {order.supplier_company_id === activeOrgId && (order.payment_declared_usd ?? 0) > 0 && order.payment_status !== "paid" && order.status !== "disputed" && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => setDialog({ kind: "confirm", order: { id: order.id, total: order.total_contract_value_usd, declared: order.payment_declared_usd ?? 0 } })}
                        >
                          Confirm payment received
                        </Button>
                      )}
                    </div>
                  )}
                  {["po_issued", "coo_in_progress", "shipped"].includes(order.status) && (
                    <div className="mt-3">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() =>
                          setDialog({ kind: order.status === "po_issued" ? "cancel" : "dispute", order: { id: order.id, total: order.total_contract_value_usd, declared: 0 } })
                        }
                      >
                        {order.status === "po_issued" ? "Cancel order" : "Raise a dispute"}
                      </Button>
                    </div>
                  )}

                  <div className="mt-3 flex flex-wrap gap-2">
                    {Object.entries(order.documents_checklist ?? {}).map(([docName, docStatus]) => {
                      const nextDocStatus: "pending" | "draft" | "ready" | "verified" =
                        docStatus === "pending"
                          ? "draft"
                          : docStatus === "draft" || docStatus === "submitted_dgft"
                          ? "ready"
                          : (docStatus === "ready" || docStatus === "issued") && order.buyer_company_id === activeOrgId // only the buyer can verify
                          ? "verified"
                          : "pending";
                      return (
                        <button
                          key={docName}
                          type="button"
                          title={`Click to advance status to ${nextDocStatus}`}
                          onClick={() =>
                            updateDocMutation.mutate({
                              orderId: order.id,
                              document_name: docName,
                              status: nextDocStatus,
                            })
                          }
                          className="transition hover:scale-[1.02]"
                        >
                          <Badge
                            tone={
                              docStatus === "issued" || docStatus === "verified" || docStatus === "ready"
                                ? "positive"
                                : docStatus === "draft" || docStatus === "submitted_dgft"
                                ? "warning"
                                : "neutral"
                            }
                          >
                            {docName.replace(/_/g, " ")}: {docStatus}
                          </Badge>
                        </button>
                      );
                    })}
                  </div>

                  {/* Private Tenant-Isolated Document Vault Attachments */}
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--line)] pt-2.5">
                    <div className="flex flex-wrap items-center gap-2 text-[11.5px]">
                      <span className="font-medium text-[var(--muted)]">Signed vault files:</span>
                      {(vaultDocsQuery.data ?? [])
                        .filter((d) => d.resource_id === order.id)
                        .map((doc) => (
                          <a
                            key={doc.id}
                            href={`/api/v1${doc.signed_download_path}`}
                            download={doc.filename}
                            className="inline-flex items-center gap-1 rounded-full border border-[var(--line)] bg-[var(--surface)] px-2.5 py-1 font-medium text-[var(--brand)] hover:border-[var(--brand)]"
                          >
                            <FileText className="h-3 w-3" />
                            <span>{doc.filename}</span>
                            <Download className="h-3 w-3 opacity-75" />
                          </a>
                        ))}
                      {(vaultDocsQuery.data ?? []).filter((d) => d.resource_id === order.id).length === 0 && (
                        <span className="text-[var(--muted)]">No files attached</span>
                      )}
                    </div>

                    <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--surface)] px-3 py-1 text-[11.5px] font-medium text-[var(--ink)] transition hover:border-[var(--brand)] hover:text-[var(--brand)]">
                      <Upload className="h-3 w-3 text-[var(--brand)]" />
                      <span>{uploadDocMutation.isPending ? "Uploading…" : "Attach PDF / CoO"}</span>
                      <input
                        type="file"
                        accept=".pdf,.png,.jpg,.jpeg,.csv,.txt,.xlsx,.docx"
                        className="sr-only"
                        onChange={(e) => {
                          const file = e.target.files?.[0];
                          if (!file) return;
                          const fd = new FormData();
                          fd.append("resource_type", "order");
                          fd.append("resource_id", order.id);
                          fd.append("doc_category", "commercial_invoice");
                          fd.append("file", file);
                          uploadDocMutation.mutate(fd);
                          e.target.value = "";
                        }}
                      />
                    </label>
                  </div>
                </div>
              );
            })}

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--line)] pt-3">
              <div className="num text-[12.5px] text-[var(--muted)]">
                Page {currentPage} of {totalPages} ({totalOrders} orders)
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={currentPage <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="page-btn disabled:opacity-40"
                  aria-label="Previous page"
                >
                  <ChevronLeft className="h-4 w-4" />
                </button>
                {Array.from({ length: totalPages }, (_, i) => i + 1).map((pNum) => (
                  <button
                    key={pNum}
                    type="button"
                    aria-current={pNum === currentPage ? "page" : undefined}
                    onClick={() => setPage(pNum)}
                    className="page-btn num"
                  >
                    {pNum}
                  </button>
                ))}
                <button
                  type="button"
                  disabled={currentPage >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="page-btn disabled:opacity-40"
                  aria-label="Next page"
                >
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>
        )}
      </Panel>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <Panel title="Issue purchase order" subtitle={`HS ${hsCode} contract`}>
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2">
              <InputField label="Destination" error={orderErrors.destination_iso2}>
                <SelectCombobox options={countryOptions} value={destIso} onChange={setDestIso} />
              </InputField>
              <InputField label="Incoterm">
                <SelectCombobox
                  searchable={false}
                  options={incotermOptions}
                  value={incoterm}
                  onChange={(v) => setIncoterm(v as IncotermType)}
                />
              </InputField>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <InputField label="Quantity" error={orderErrors.quantity}>
                <input
                  type="number"
                  value={qty}
                  onChange={(e) => setQty(Number(e.target.value) || 1)}
                  className={`${inputClass} num`}
                />
              </InputField>
              <InputField label="Agreed unit USD" error={orderErrors.agreed_unit_price_usd}>
                <input
                  type="number"
                  value={unitPrice}
                  onChange={(e) => setUnitPrice(Number(e.target.value) || 1)}
                  className={`${inputClass} num`}
                />
              </InputField>
            </div>
            <InputField label="Payment terms">
              <input value={paymentTerms} onChange={(e) => setPaymentTerms(e.target.value)} className={inputClass} />
            </InputField>
            <Button
              variant="primary"
              className="w-full"
              loading={createOrderMutation.isPending}
              onClick={() => {
                const buyers = (companiesQuery.data ?? []).filter((c) => c.role !== "exporter");
                const buyerId = buyers[0]?.id ?? "comp_gb_midlands_eng";
                const supplierId = activeOrgId === "platform_admin" ? "comp_in_kovai_motors" : activeOrgId;
                createOrderMutation.mutate({
                  buyer_company_id: buyerId,
                  supplier_company_id: supplierId,
                  hs_code: hsCode,
                  destination_iso2: destIso,
                  quantity: qty,
                  agreed_unit_price_usd: unitPrice,
                  incoterm,
                  payment_terms: paymentTerms,
                });
              }}
            >
              <Plus className="h-3.5 w-3.5" />
              Issue PO
            </Button>
          </div>
        </Panel>

        <Panel title="Freight lane estimator" subtitle={`${originCountry} → ${destIso}`}>
          <div className="space-y-3">
            <InputField label="Transport mode">
              <SelectCombobox
                searchable={false}
                options={freightOptions}
                value={freightMode}
                onChange={(v) => setFreightMode(v as "SEA_FCL" | "SEA_LCL" | "AIR")}
              />
            </InputField>
            <InputField label="Cargo net weight (kg)">
              <input
                type="number"
                value={freightWeightKg}
                onChange={(e) => setFreightWeightKg(Number(e.target.value) || 10)}
                className={`${inputClass} num`}
              />
            </InputField>
            {freightQuery.data && (
              <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-3.5">
                <div className="text-[11.5px] text-[var(--muted)]">Estimated freight</div>
                <div className="num font-serif text-[22px] font-semibold text-[var(--brand)]">
                  {formatMoney(freightQuery.data.estimated_freight_usd, currency, fxRates)}
                </div>
                <div className="mt-1 text-[12px] text-[var(--ink)]">
                  Transit: {freightQuery.data.estimated_transit_time}
                </div>
                <div className="text-[11px] text-[var(--muted)]">
                  {formatProvenance(undefined, freightQuery.data.source, "reference", freightQuery.data.valid_until_utc)}
                </div>
              </div>
            )}
          </div>
        </Panel>

        <Panel title="Payment & sovereign risk check" subtitle={`Evaluating ${destIso} terms`}>
          <div className="space-y-3">
            <InputField label="Payment settlement method">
              <SelectCombobox
                searchable={false}
                options={paymentOptions}
                value={riskMethod}
                onChange={(v) => setRiskMethod(v as "LC" | "TT_ADVANCE" | "OPEN_ACCOUNT" | "CAD")}
              />
            </InputField>
            <InputField label="Exposure value (USD)">
              <input
                type="number"
                value={riskAmountUsd}
                onChange={(e) => setRiskAmountUsd(Number(e.target.value) || 100)}
                className={`${inputClass} num`}
              />
            </InputField>
            {riskQuery.data && (
              <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-3.5">
                <div className="flex items-center justify-between">
                  <span className="text-[12px] text-[var(--muted)]">Composite risk</span>
                  <Badge
                    tone={
                      riskQuery.data.risk_band === "low"
                        ? "positive"
                        : riskQuery.data.risk_band === "medium"
                        ? "warning"
                        : "risk"
                    }
                  >
                    <ShieldCheck className="h-3 w-3" />
                    {riskQuery.data.risk_band} ({riskQuery.data.composite_risk_score})
                  </Badge>
                </div>
                <p className="mt-2 text-[12px] text-[var(--ink)]">{riskQuery.data.recommendation}</p>
              </div>
            )}
          </div>
        </Panel>
      </div>
      <FormDialog
        open={dialog !== null}
        onClose={() => setDialog(null)}
        busy={paymentMutation.isPending || exceptionMutation.isPending}
        title={
          dialog?.kind === "declare" ? "Declare a payment you sent"
            : dialog?.kind === "confirm" ? "Confirm payment received"
            : dialog?.kind === "cancel" ? "Cancel this order"
            : "Raise a dispute"
        }
        subtitle={dialog ? `Order ${dialog.order.id}` : undefined}
        submitLabel={dialog?.kind === "declare" ? "Record payment" : dialog?.kind === "confirm" ? "Confirm" : dialog?.kind === "cancel" ? "Cancel order" : "Send dispute"}
        fields={
          !dialog ? []
            : dialog.kind === "declare"
            ? [
                { name: "amount", label: "Amount you sent (USD)", kind: "number", min: 0, max: Math.max(0, dialog.order.total - dialog.order.declared), defaultValue: String(Math.max(0, dialog.order.total - dialog.order.declared)), help: `Contract value $${dialog.order.total.toLocaleString()}; already declared $${dialog.order.declared.toLocaleString()}.` },
                { name: "reference", label: "Bank transfer / L-C reference", kind: "text", minLength: 3, help: "The supplier uses this to match the payment." },
              ]
            : dialog.kind === "confirm"
            ? [{ name: "amount", label: "Total received in your account so far (USD)", kind: "number", min: 0, max: dialog.order.declared, defaultValue: String(dialog.order.declared), help: `The buyer declared $${dialog.order.declared.toLocaleString()}.` }]
            : [{ name: "reason", label: dialog.kind === "cancel" ? "Why are you cancelling?" : "Describe the problem for the reviewer", kind: "textarea", minLength: 5 }]
        }
        onSubmit={(v) => {
          if (!dialog) return;
          if (dialog.kind === "declare") paymentMutation.mutate({ orderId: dialog.order.id, kind: "declare", amount: Number(v.amount), reference: v.reference });
          else if (dialog.kind === "confirm") paymentMutation.mutate({ orderId: dialog.order.id, kind: "confirm", amount: Number(v.amount) });
          else exceptionMutation.mutate({ orderId: dialog.order.id, kind: dialog.kind, reason: v.reason });
        }}
      />
    </div>
  );
}
