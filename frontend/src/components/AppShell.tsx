"use client";

import { NotificationBell } from "@/components/NotificationBell";
import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { CountryDrawer } from "@/components/CountryDrawer";
import { AccentName, useWorkspace } from "@/components/Providers";
import { AccountBanner } from "@/components/AccountBanner";
import { ApiStatusBanner } from "@/components/ApiStatusBanner";
import { Button, InputField, Modal, SelectCombobox, SelectOption, Tooltip, inputClass, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { formatConvertedAmount, formatShortDate } from "@/lib/format";
import {
  ArrowLeftRight,
  BarChart2,
  BookOpen,
  Building2,
  Calculator,
  ChevronDown,
  ClipboardList,
  Coins,
  Compass,
  FileSpreadsheet,
  Globe2,
  Handshake,
  Lock,
  LogOut,
  MapPin,
  Menu,
  Moon,
  Package,
  PanelLeftClose,
  PanelLeftOpen,
  Palette,
  PlugZap,
  Sun,
  TrendingUp,
  UserCheck,
  X,
} from "lucide-react";

export function AppShell({
  title,
  subtitle,
  activeSection,
  onSelectSection,
  children,
}: {
  title: string;
  subtitle: string;
  activeSection?: string;
  onSelectSection?: (sec: string) => void;
  children: React.ReactNode;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [converterOpen, setConverterOpen] = useState(false);
  const [loginModalOpen, setLoginModalOpen] = useState(false);
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [loginBusy, setLoginBusy] = useState(false);
  const [signupMode, setSignupMode] = useState(false);
  const [signupName, setSignupName] = useState("");
  const [signupCompany, setSignupCompany] = useState("");
  const [signupCountry, setSignupCountry] = useState("IN");
  const [signupRole, setSignupRole] = useState<"exporter" | "importer" | "distributor">("exporter");
  const [signupConsent, setSignupConsent] = useState(false);
  const [authView, setAuthView] = useState<"main" | "forgot" | "reset" | "invite">("main");
  const [resetToken, setResetToken] = useState("");
  const [inviteToken, setInviteToken] = useState("");
  const [inviteName, setInviteName] = useState("");
  const { toast } = useToast();
  const [convAmount, setConvAmount] = useState("1000");
  const [convFrom, setConvFrom] = useState("USD");
  const [convTo, setConvTo] = useState("INR");
  const profileRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (profileRef.current && !profileRef.current.contains(e.target as Node)) {
        setProfileMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const pwClasses = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((r) => r.test(loginPassword)).length;
  const passwordOk = loginPassword.length >= 10 && pwClasses >= 3;
  const emailOk = /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(loginEmail);
  const signupFormValid =
    emailOk && passwordOk && signupName.trim().length >= 2 && signupCompany.trim().length >= 2 && signupCountry.length === 2;

  // Links from emails: ?reset_password=<token> and ?verify_email=<token>
  useEffect(() => {
    // Tokens arrive in the URL fragment (never sent to servers or referrers); the query form is still accepted for old emails.
    const params = new URLSearchParams(window.location.hash.replace(/^#/, "") || window.location.search);
    const reset = params.get("reset_password");
    const verify = params.get("verify_email");
    const invite = params.get("accept_invite");
    if (!reset && !verify && !invite) return;
    const clean = new URL(window.location.href);
    clean.hash = "";
    clean.searchParams.delete("reset_password");
    clean.searchParams.delete("verify_email");
    clean.searchParams.delete("accept_invite");
    window.history.replaceState({}, "", clean.toString());
    if (reset) {
      // deferred: opening the dialog is a reaction to the URL, not state derived during render
      window.setTimeout(() => {
        setResetToken(reset);
        setAuthView("reset");
        setLoginModalOpen(true);
      }, 0);
    }
    if (invite) {
      window.setTimeout(() => {
        setInviteToken(invite);
        setAuthView("invite");
        setLoginModalOpen(true);
      }, 0);
    }
    if (verify) {
      api
        .verifyEmail(verify)
        .then(() => toast({ title: "Email confirmed", description: "Thanks, your email address is verified.", tone: "success" }))
        .catch((e: Error) => toast({ title: "Could not verify email", description: e.message, tone: "error" }));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const {
    hsCode,
    setHsCode,
    originCountry,
    setOriginCountry,
    perspective,
    setPerspective,
    actorOrg,
    setActorOrg,
    currency,
    setCurrency,
    theme,
    setTheme,
    accent,
    setAccent,
    authUser,
    loginWithAccount,
    registerWithAccount,
    acceptInvitation,
    logoutAccount,
  } = useWorkspace();

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: api.getHealth,
    refetchInterval: 30_000,
  });

  const productsQuery = useQuery({
    queryKey: ["products-all"],
    queryFn: () => api.getProducts({ page: 1, pageSize: 7000 }),
  });

  const activeProductQuery = useQuery({
    queryKey: ["product-by-code", hsCode],
    queryFn: () => api.getProductByCode(hsCode),
    enabled: Boolean(hsCode),
  });

  const countriesQuery = useQuery({
    queryKey: ["countries-all"],
    queryFn: () => api.getCountries({ page: 1, pageSize: 300 }),
  });

  const rolesQuery = useQuery({
    queryKey: ["roles"],
    queryFn: api.getRoles,
  });

  const orgsQuery = useQuery({
    queryKey: ["organizations"],
    queryFn: api.getOrganizations,
  });

  const fxQuery = useQuery({
    queryKey: ["fx-rates"],
    queryFn: () => api.getFxRates(),
  });

  const metadataQuery = useQuery({
    queryKey: ["reference-metadata", hsCode, originCountry],
    queryFn: () => api.getReferenceMetadata({ hs_code: hsCode, origin: originCountry, perspective }),
  });

  const productOptions = useMemo<SelectOption[]>(() => {
    const catalog = productsQuery.data?.items ?? [];
    const seen = new Set<string>();
    const opts: SelectOption[] = [];
    if (activeProductQuery.data) {
      const h = activeProductQuery.data;
      seen.add(h.code);
      opts.push({
        value: h.code,
        label: `${h.code} · ${h.title}`,
        group: `Ch. ${h.chapter} — ${h.chapter_title || h.sector}`,
        sublabel: h.default_unit,
      });
    }
    for (const h of catalog) {
      if (seen.has(h.code)) continue;
      seen.add(h.code);
      opts.push({
        value: h.code,
        label: `${h.code} · ${h.title}`,
        group: `Ch. ${h.chapter} — ${h.chapter_title || h.sector}`,
        sublabel: h.default_unit,
      });
    }
    return opts;
  }, [activeProductQuery.data, productsQuery.data]);

  const countryOptions = useMemo<SelectOption[]>(() => {
    return (countriesQuery.data?.items ?? []).map((c) => ({
      value: c.iso2,
      label: c.name,
      group: c.region,
      prefix: c.flag_emoji,
      sublabel: c.iso2,
    }));
  }, [countriesQuery.data]);

  const roleOptions = useMemo<SelectOption[]>(() => {
    return (rolesQuery.data ?? []).map((r) => ({
      value: r.perspective_code,
      label: `${r.label} view`,
      sublabel: r.description,
    }));
  }, [rolesQuery.data]);

  const orgOptions = useMemo<SelectOption[]>(() => {
    return (orgsQuery.data ?? []).map((o) => ({
      value: `${o.id}|${o.role}`,
      label: `${o.name} (${o.role})`,
      prefix: o.flag_emoji,
      sublabel: o.default_hs_code,
    }));
  }, [orgsQuery.data]);

  const currencyOptions = useMemo<SelectOption[]>(() => {
    return Object.keys(fxQuery.data?.rates ?? {}).map((c) => ({
      value: c,
      label: c,
    }));
  }, [fxQuery.data?.rates]);

  const convertedValue = useMemo(() => {
    const rates = fxQuery.data?.rates;
    const amt = Number(convAmount) || 0;
    if (!rates || !rates[convFrom] || !rates[convTo]) return 0;
    const inUsd = amt / rates[convFrom];
    return inUsd * rates[convTo];
  }, [convAmount, convFrom, convTo, fxQuery.data]);

  const activeOrgMeta = useMemo(
    () => (orgsQuery.data ?? []).find((o) => `${o.id}|${o.role}` === actorOrg),
    [orgsQuery.data, actorOrg]
  );

  const navLinks = [
    { id: "opportunities", label: "Opportunities", icon: <TrendingUp className="h-4 w-4 shrink-0" />, href: "/?tab=opportunities" },
    { id: "reports", label: "Reports", icon: <BarChart2 className="h-4 w-4 shrink-0" />, href: "/reports" },
    { id: "landed-cost", label: "Landed cost", icon: <Calculator className="h-4 w-4 shrink-0" />, href: "/?tab=landed-cost" },
    { id: "fta", label: "FTA matrix", icon: <FileSpreadsheet className="h-4 w-4 shrink-0" />, href: "/?tab=fta" },
    {
      id: "marketplace",
      label: "Marketplace",
      icon: <Handshake className="h-4 w-4 shrink-0" />,
      href: "/?tab=marketplace",
      badge: healthQuery.data?.open_rfqs_count ?? 0,
    },
    {
      id: "orders",
      label: "Orders",
      icon: <ClipboardList className="h-4 w-4 shrink-0" />,
      href: "/?tab=orders",
      badge: healthQuery.data?.pending_orders_count ?? 0,
    },
    { id: "advisor", label: "Trade advisor", icon: <BookOpen className="h-4 w-4 shrink-0" />, href: "/?tab=advisor" },
    { id: "countries", label: "Regions & countries", icon: <Globe2 className="h-4 w-4 shrink-0" />, href: `/countries/${originCountry || "IN"}` },
    { id: "integrations", label: "Exports & Integrations", icon: <PlugZap className="h-4 w-4 shrink-0" />, href: "/integrations" },
  ];

  const handleNavClick = (id: string, href: string) => {
    setMobileNavOpen(false);
    if (id === "reports" || id === "countries" || id === "integrations") {
      router.push(href);
      return;
    }
    if (pathname === "/" && onSelectSection) {
      onSelectSection(id);
    } else {
      router.push(href);
    }
  };

  const renderSidebarBody = (collapsed: boolean) => (
    <div className="flex h-full flex-col justify-between p-3">
      <div>
        <div className="flex items-center justify-between gap-2 px-1 pb-5">
          <Link href="/" className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[var(--brand)] text-white shadow-sm">
              <Compass className="h-5 w-5" />
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <div className="truncate font-serif text-[16px] font-semibold tracking-tight text-[var(--ink)]">
                  TradeBridge
                </div>
                <div className="truncate text-[11px] text-[var(--muted)]">Global trade desk</div>
              </div>
            )}
          </Link>
          <button
            type="button"
            onClick={() => setSidebarCollapsed((v) => !v)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden rounded-lg p-1.5 text-[var(--muted)] hover:bg-[var(--surface)] hover:text-[var(--ink)] lg:inline-flex"
          >
            {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
          </button>
        </div>

        {!collapsed && (
          <div className="px-2 pb-2 text-[11px] font-medium text-[var(--muted)]">Workspace</div>
        )}
        <nav className="space-y-1">
          {navLinks.map((item) => {
            const isActive =
              (item.id === "reports" && pathname.startsWith("/reports")) ||
              (item.id === "integrations" && pathname.startsWith("/integrations")) ||
              (item.id === "countries" &&
                (pathname.startsWith("/countries") || pathname.startsWith("/regions"))) ||
              (pathname === "/" && activeSection === item.id);
            return (
              <button
                key={item.id}
                type="button"
                title={collapsed ? item.label : undefined}
                aria-current={isActive ? "page" : undefined}
                onClick={() => handleNavClick(item.id, item.href)}
                className={`group nav-item w-full text-left text-[13.5px] ${collapsed ? "justify-center !px-2" : "justify-between"}`}
              >
                <span className="flex min-w-0 items-center gap-2.5">
                  {item.icon}
                  {!collapsed && <span className="truncate">{item.label}</span>}
                </span>
                {!collapsed && item.badge ? (
                  <span className="num inline-flex min-w-[20px] items-center justify-center rounded-full bg-[var(--brand-soft)] px-1.5 py-0.5 text-[10.5px] font-semibold text-[var(--brand)]">
                    {item.badge}
                  </span>
                ) : null}
                {collapsed && (
                  <span className="pointer-events-none absolute left-full top-1/2 z-50 ml-3 hidden -translate-y-1/2 whitespace-nowrap rounded-lg border border-[var(--line)] bg-[var(--surface)] px-2.5 py-1 text-[11.5px] font-medium text-[var(--ink)] shadow-lg group-hover:block">
                    {item.label}
                    {item.badge ? ` (${item.badge})` : ""}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>

      <Tooltip
        content={
          healthQuery.data
            ? `${healthQuery.data.countries_count} countries · ${healthQuery.data.hs_codes_count.toLocaleString()} HS codes · ${healthQuery.data.observations_count.toLocaleString()} flows · ${healthQuery.data.db_engine}`
            : healthQuery.isError
            ? "Backend API unreachable"
            : "Checking backend telemetry…"
        }
      >
        <div
          className={`flex items-center gap-2 rounded-xl border border-[var(--line)] bg-[var(--surface)]/90 px-2.5 py-2 text-[11.5px] text-[var(--muted)] ${
            collapsed ? "justify-center" : "w-full justify-between"
          }`}
        >
          <span className="inline-flex items-center gap-1.5 font-medium text-[var(--ink)]">
            <span
              className={`h-2 w-2 rounded-full ${
                healthQuery.isError
                  ? "bg-[var(--bad)]"
                  : healthQuery.isLoading
                  ? "bg-[var(--warn)]"
                  : "bg-[var(--good)]"
              }`}
            />
            {!collapsed && (
              <span>
                {healthQuery.isError
                  ? "API offline"
                  : `API ${healthQuery.data?.api_version ?? "v1"} · Healthy`}
              </span>
            )}
          </span>
          {!collapsed && healthQuery.data && (
            <span className="num text-[10.5px] text-[var(--muted)]">Live</span>
          )}
        </div>
      </Tooltip>
    </div>
  );

  const accentChoices = metadataQuery.data?.accent_options ?? [];

  return (
    <div className="flex min-h-screen bg-[var(--bg)] text-[var(--ink)]">
      <aside
        className={`sidebar fixed inset-y-0 left-0 z-30 hidden lg:block ${
          sidebarCollapsed ? "w-[68px]" : "w-60"
        }`}
      >
        {renderSidebarBody(sidebarCollapsed)}
      </aside>

      {mobileNavOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#1F2933]/30 backdrop-blur-[2px]"
            onClick={() => setMobileNavOpen(false)}
          />
          <aside className="sidebar relative z-50 w-64">
            <button
              type="button"
              onClick={() => setMobileNavOpen(false)}
              aria-label="Close navigation"
              className="absolute right-3 top-4 rounded-full p-1 text-[var(--muted)] hover:bg-[var(--surface)]"
            >
              <X className="h-4 w-4" />
            </button>
            {renderSidebarBody(false)}
          </aside>
        </div>
      )}

      <div
        className={`flex min-w-0 flex-1 flex-col transition-all duration-300 ${
          sidebarCollapsed ? "lg:pl-[68px]" : "lg:pl-60"
        }`}
      >
        <header className="navbar flex flex-wrap items-center justify-between gap-2.5 px-4 py-2.5 lg:px-6">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation"
              className="rounded-full border border-[var(--line)] bg-[var(--surface)] p-2 text-[var(--ink)] lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>

            <div
              role="region"
              aria-label="Trade context bar"
              className="flex flex-wrap items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--surface-2)]/70 p-1"
            >
              <div className="w-[245px]">
                <SelectCombobox
                  ariaLabel="Select HS Code"
                  variant="pill"
                  className="w-full justify-between"
                  options={productOptions}
                  value={hsCode}
                  onChange={setHsCode}
                  loading={productsQuery.isLoading && !activeProductQuery.data}
                  placeholder="Search 6,800+ HS codes or chapters…"
                  icon={<Package className="h-3.5 w-3.5 shrink-0 text-[var(--brand)]" />}
                  popoverWidthClass="w-[380px]"
                />
              </div>

              <div className="w-[172px]">
                <SelectCombobox
                  ariaLabel="Origin Country"
                  variant="pill"
                  className="w-full justify-between"
                  options={countryOptions}
                  value={originCountry}
                  onChange={setOriginCountry}
                  loading={countriesQuery.isLoading}
                  selectedPrefix="From "
                  placeholder="Search all ISO-3166 countries…"
                  icon={<MapPin className="h-3.5 w-3.5 shrink-0 text-[var(--brand)]" />}
                />
              </div>

              <div className="hidden w-[166px] sm:block">
                <SelectCombobox
                  ariaLabel="Global Perspective"
                  variant="pill"
                  className="w-full justify-between"
                  searchable={false}
                  options={roleOptions}
                  value={perspective}
                  onChange={setPerspective}
                  loading={rolesQuery.isLoading}
                  icon={<UserCheck className="h-3.5 w-3.5 shrink-0 text-[var(--brand)]" />}
                  popoverWidthClass="w-[260px]"
                />
              </div>
            </div>
          </div>

          <div ref={profileRef} className="relative flex items-center gap-2">
            <NotificationBell />
            <button
              type="button"
              onClick={() => setProfileMenuOpen((v) => !v)}
              aria-expanded={profileMenuOpen}
              aria-label="Open organization profile and desk preferences"
              className="inline-flex items-center gap-2 rounded-full border border-[var(--line)] bg-[var(--surface)] px-2.5 py-1.5 sm:px-3.5 text-[12.5px] font-medium text-[var(--ink)] shadow-sm transition hover:border-[var(--brand)]/60"
            >
              <Building2 className="h-3.5 w-3.5 text-[var(--brand)]" />
              <span className="max-w-[64px] truncate sm:max-w-[160px]">
                {activeOrgMeta ? `${activeOrgMeta.flag_emoji} ${activeOrgMeta.name}` : "Desk profile"}
              </span>
              <span className="rounded-full bg-[var(--brand-soft)] px-2 py-0.5 text-[11px] font-semibold text-[var(--brand)]">
                {currency}
              </span>
              <ChevronDown className={`h-3.5 w-3.5 text-[var(--muted)] transition-transform ${profileMenuOpen ? "rotate-180" : ""}`} />
            </button>

            {profileMenuOpen && (
              <div className="popover-enter absolute right-0 top-full z-50 mt-2 w-[min(340px,calc(100vw-1.5rem))] space-y-4 rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4 shadow-2xl">
                <div className="flex items-center justify-between border-b border-[var(--line)] pb-2.5">
                  <div>
                    <div className="font-serif text-[14px] font-semibold text-[var(--ink)]">
                      Desk profile &amp; currency
                    </div>
                    <div className="text-[11px] text-[var(--muted)]">
                      Tenant workspace, ISO-4217 currency &amp; appearance
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setProfileMenuOpen(false)}
                    className="rounded-full p-1 text-[var(--muted)] hover:bg-[var(--surface-2)]"
                    aria-label="Close profile menu"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>

                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-[11.5px] font-medium text-[var(--muted)]">
                      {authUser ? "Authenticated user" : "Active organization tenant"}
                    </span>
                    {authUser ? (
                      <button
                        type="button"
                        onClick={() => {
                          logoutAccount();
                          toast({ title: "Signed out to workspace switcher", tone: "info" });
                        }}
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-[var(--bad)] hover:underline"
                      >
                        <LogOut className="h-3 w-3" /> Sign out
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={() => {
                          setProfileMenuOpen(false);
                          setLoginModalOpen(true);
                        }}
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-[var(--brand)] hover:underline"
                      >
                        <Lock className="h-3 w-3" /> Sign in with JWT
                      </button>
                    )}
                  </div>
                  {authUser && (
                    <div className="rounded-lg border border-[var(--line)] bg-[var(--brand-soft)] px-2.5 py-1.5 text-[11.5px]">
                      <div className="font-semibold text-[var(--ink)]">{authUser.full_name}</div>
                      <div className="text-[var(--muted)]">{authUser.email} · {authUser.role}</div>
                    </div>
                  )}
                  <SelectCombobox
                    ariaLabel="Active Organization Tenant"
                    options={orgOptions}
                    value={actorOrg}
                    onChange={(val) => {
                      const matched = (orgsQuery.data ?? []).find((o) => `${o.id}|${o.role}` === val);
                      setActorOrg(val, matched);
                    }}
                    loading={orgsQuery.isLoading}
                    icon={<Building2 className="h-3.5 w-3.5 shrink-0 text-[var(--brand)]" />}
                    popoverWidthClass="w-[310px]"
                  />
                </div>

                <div className="space-y-2 border-t border-[var(--line)] pt-3">
                  <div className="flex items-center justify-between">
                    <span className="text-[11.5px] font-medium text-[var(--muted)]">Display currency</span>
                    {fxQuery.data?.fetched_at && (
                      <span className="text-[10.5px] text-[var(--muted)]">
                        Rates as of {formatShortDate(fxQuery.data.fetched_at)}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="flex-1">
                      <SelectCombobox
                        ariaLabel="Global Display Currency"
                        options={currencyOptions}
                        value={currency}
                        onChange={setCurrency}
                        loading={fxQuery.isLoading}
                        icon={<Coins className="h-3.5 w-3.5 shrink-0 text-[var(--brand)]" />}
                        popoverWidthClass="w-[240px]"
                      />
                    </div>
                    <button
                      type="button"
                      onClick={() => setConverterOpen((v) => !v)}
                      className="inline-flex items-center gap-1 rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/70 px-3 py-2 text-[11.5px] font-medium text-[var(--ink)] hover:border-[var(--brand)]"
                    >
                      <ArrowLeftRight className="h-3.5 w-3.5 text-[var(--brand)]" />
                      Converter
                    </button>
                  </div>

                  {converterOpen && (
                    <div className="space-y-2 rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/50 p-3 text-[12px]">
                      <input
                        type="number"
                        min="0"
                        step="any"
                        aria-label="FX conversion amount"
                        value={convAmount}
                        onChange={(e) => setConvAmount(e.target.value)}
                        className="field num w-full"
                      />
                      <div className="grid grid-cols-2 gap-2">
                        <SelectCombobox
                          options={currencyOptions}
                          value={convFrom}
                          onChange={setConvFrom}
                          ariaLabel="From currency"
                          popoverWidthClass="w-[180px]"
                        />
                        <SelectCombobox
                          options={currencyOptions}
                          value={convTo}
                          onChange={setConvTo}
                          ariaLabel="To currency"
                          popoverWidthClass="w-[180px]"
                        />
                      </div>
                      <div className="rounded-lg bg-[var(--surface)] px-3 py-1.5 text-center">
                        <div className="num font-serif text-[16px] font-semibold text-[var(--brand)]">
                          {formatConvertedAmount(convertedValue, convTo)}
                        </div>
                      </div>
                      <div className="text-[10.5px] text-[var(--muted)]">
                        {currencyOptions.length} ISO-4217 currencies · {fxQuery.data?.source ?? "ECB / Frankfurter"}
                      </div>
                    </div>
                  )}
                </div>

                <div className="space-y-2.5 border-t border-[var(--line)] pt-3">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-[11.5px] font-medium text-[var(--muted)]">
                      <Palette className="h-3.5 w-3.5" /> Theme &amp; accent
                    </span>
                    <button
                      type="button"
                      onClick={() => setTheme(theme === "light" ? "dark" : "light")}
                      className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--surface-2)]/70 px-2.5 py-1 text-[11.5px] font-medium text-[var(--ink)] hover:border-[var(--brand)]"
                    >
                      {theme === "light" ? <Moon className="h-3 w-3" /> : <Sun className="h-3 w-3" />}
                      {theme === "light" ? "Dark" : "Light"}
                    </button>
                  </div>
                  <div className="grid grid-cols-5 gap-1.5">
                    {accentChoices.map((ac) => (
                      <button
                        key={ac.id}
                        type="button"
                        onClick={() => setAccent(ac.id as AccentName)}
                        title={ac.label}
                        className={`flex flex-col items-center gap-1 rounded-lg border px-1.5 py-1.5 text-[10px] ${
                          accent === ac.id
                            ? "border-[var(--brand)] bg-[var(--brand-soft)] font-semibold text-[var(--brand)]"
                            : "border-[var(--line)] text-[var(--muted)] hover:bg-[var(--surface-2)]"
                        }`}
                      >
                        <span className="h-3 w-3 rounded-full" style={{ backgroundColor: ac.hex }} />
                        <span className="truncate">{ac.label.split(" ")[0]}</span>
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        </header>

        <ApiStatusBanner />
        <AccountBanner />
        <main className="w-full flex-1 px-4 pb-16 pt-6 lg:px-7">
          <div className="mb-6 grid grid-cols-1 items-end gap-3 lg:grid-cols-12">
            <div className="lg:col-span-8">
              <h1 className="hero-display font-semibold text-[var(--ink)]">{title}</h1>
              <p className="mt-1.5 text-[14px] text-[var(--muted)]">{subtitle}</p>
            </div>
            <div className="flex flex-col items-start text-[12.5px] text-[var(--muted)] lg:col-span-4 lg:items-end">
              <span className="truncate max-w-full">
                Active product:{" "}
                <span className="num font-semibold text-[var(--brand)]">
                  {hsCode}
                  {activeProductQuery.data?.title ? ` · ${activeProductQuery.data.title}` : ""}
                </span>
              </span>
              <span>
                Origin: <span className="font-semibold text-[var(--ink)]">{originCountry}</span> ·{" "}
                <span className="capitalize">{perspective.replace(/_/g, " ")}</span> ·{" "}
                <span className="num font-medium">{currency}</span>
              </span>
            </div>
          </div>

          <div className="w-full">{children}</div>
        </main>
      </div>

      <CountryDrawer />

      <Modal
        open={loginModalOpen}
        onClose={() => {
          setLoginModalOpen(false);
          setAuthView("main");
        }}
        title={signupMode ? "Create an Organization Account" : "Sign in with Organization Account"}
        subtitle="Passwords are verified server-side (PBKDF2) and sessions use signed JWT Bearer tokens"
      >
        {authView === "forgot" && (
          <div className="space-y-3.5">
            <p className="text-xs text-[var(--ink-muted)]">Enter your work email and we will send a reset link that is valid for 30 minutes.</p>
            <InputField label="Work email">
              <input type="email" value={loginEmail} onChange={(e) => setLoginEmail(e.target.value)} className={inputClass} />
            </InputField>
            <Button
              variant="primary"
              className="w-full"
              loading={loginBusy}
              disabled={!emailOk}
              onClick={() => {
                setLoginBusy(true);
                void api
                  .requestPasswordReset(loginEmail)
                  .then((r) => toast({ title: "Check your inbox", description: r.message, tone: "success" }))
                  .catch((e: Error) => toast({ title: "Could not send reset link", description: e.message, tone: "error" }))
                  .finally(() => setLoginBusy(false));
              }}
            >
              Send reset link
            </Button>
            <button type="button" onClick={() => setAuthView("main")} className="w-full text-center text-[11px] text-[var(--brand)] hover:underline">
              Back to sign in
            </button>
          </div>
        )}
        {authView === "invite" && (
          <div className="space-y-3.5">
            <p className="text-[12px] text-[var(--ink-muted)]">
              You were invited to join your company on TradeBridge. Choose a password to finish.
            </p>
            <InputField label="Your full name">
              <input value={inviteName} onChange={(e) => setInviteName(e.target.value)} className={inputClass} />
            </InputField>
            <InputField label="Password (10+ characters, mix 3 of: a-z, A-Z, 0-9, symbols)">
              <input type="password" autoComplete="new-password" value={loginPassword} onChange={(e) => setLoginPassword(e.target.value)} className={inputClass} />
            </InputField>
            <label className="flex items-start gap-2 text-[11px] text-[var(--ink-muted)]">
              <input type="checkbox" checked={signupConsent} onChange={(e) => setSignupConsent(e.target.checked)} className="mt-0.5" />
              I consent to processing of my data under the DPDP Act for trade-matching purposes.
            </label>
            <Button
              variant="primary"
              className="w-full"
              loading={loginBusy}
              disabled={!passwordOk || inviteName.trim().length < 2 || !signupConsent}
              onClick={() => {
                setLoginBusy(true);
                void acceptInvitation({ token: inviteToken, password: loginPassword, full_name: inviteName, dpdp_consent: signupConsent })
                  .then((u) => {
                    toast({ title: `Welcome, ${u.full_name}`, description: "You joined your company's workspace.", tone: "success" });
                    setLoginPassword("");
                    setAuthView("main");
                    setLoginModalOpen(false);
                  })
                  .catch((e: Error) => toast({ title: "Could not accept invitation", description: e.message, tone: "error" }))
                  .finally(() => setLoginBusy(false));
              }}
            >
              Join company
            </Button>
          </div>
        )}
        {authView === "reset" && (
          <div className="space-y-3.5">
            <InputField label="New password (10+ characters, mix 3 of: a-z, A-Z, 0-9, symbols)">
              <input type="password" autoComplete="new-password" value={loginPassword} onChange={(e) => setLoginPassword(e.target.value)} className={inputClass} />
            </InputField>
            <Button
              variant="primary"
              className="w-full"
              loading={loginBusy}
              disabled={!passwordOk}
              onClick={() => {
                setLoginBusy(true);
                void api
                  .confirmPasswordReset(resetToken, loginPassword)
                  .then(() => {
                    toast({ title: "Password updated", description: "Sign in with your new password.", tone: "success" });
                    setLoginPassword("");
                    setAuthView("main");
                  })
                  .catch((e: Error) => toast({ title: "Reset failed", description: e.message, tone: "error" }))
                  .finally(() => setLoginBusy(false));
              }}
            >
              Set new password
            </Button>
          </div>
        )}
        <div className={authView === "main" ? "space-y-3.5" : "hidden"}>
          {signupMode && (
            <>
              <InputField label="Your full name">
                <input value={signupName} onChange={(e) => setSignupName(e.target.value)} className={inputClass} />
              </InputField>
              <InputField label="Company name">
                <input value={signupCompany} onChange={(e) => setSignupCompany(e.target.value)} className={inputClass} />
              </InputField>
              <div className="grid grid-cols-2 gap-3">
                <InputField label="Country">
                  <select value={signupCountry} onChange={(e) => setSignupCountry(e.target.value)} className={inputClass}>
                    {(countriesQuery.data?.items ?? []).map((c) => (
                      <option key={c.iso2} value={c.iso2}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </InputField>
                <InputField label="Role">
                  <select
                    value={signupRole}
                    onChange={(e) => setSignupRole(e.target.value as typeof signupRole)}
                    className={inputClass}
                  >
                    <option value="exporter">Exporter</option>
                    <option value="importer">Importer</option>
                    <option value="distributor">Distributor</option>
                  </select>
                </InputField>
              </div>
            </>
          )}
          <InputField label="Work email">
            <input
              type="email"
              autoComplete="username"
              value={loginEmail}
              onChange={(e) => setLoginEmail(e.target.value)}
              className={inputClass}
            />
          </InputField>
          <InputField label={signupMode ? "Password (10+ characters, mix 3 of: a-z, A-Z, 0-9, symbols)" : "Password"}>
            <input
              type="password"
              autoComplete={signupMode ? "new-password" : "current-password"}
              value={loginPassword}
              onChange={(e) => setLoginPassword(e.target.value)}
              className={inputClass}
            />
          </InputField>
          {signupMode && loginPassword.length > 0 && !passwordOk && (
            <p className="text-[11px] text-[var(--risk)]">Use at least 10 characters mixing three of: lowercase, uppercase, digits, symbols.</p>
          )}
          {!signupMode && (
            <button type="button" onClick={() => setAuthView("forgot")} className="text-[11px] text-[var(--brand)] hover:underline">
              Forgot password?
            </button>
          )}
          {signupMode && (
            <label className="flex items-start gap-2 text-[11px] text-[var(--ink-muted)]">
              <input
                type="checkbox"
                checked={signupConsent}
                onChange={(e) => setSignupConsent(e.target.checked)}
                className="mt-0.5"
              />
              I consent to processing of my data under the DPDP Act for trade-matching purposes.
            </label>
          )}
          <Button
            variant="primary"
            className="w-full"
            loading={loginBusy}
            disabled={signupMode && (!signupConsent || !signupFormValid)}
            onClick={() => {
              setLoginBusy(true);
              const action = signupMode
                ? registerWithAccount({
                    email: loginEmail,
                    password: loginPassword,
                    full_name: signupName,
                    company_name: signupCompany,
                    country_iso2: signupCountry,
                    role: signupRole,
                    dpdp_consent: signupConsent,
                  })
                : loginWithAccount(loginEmail, loginPassword);
              void action
                .then((u) => {
                  toast({
                    title: `Signed in as ${u.full_name}`,
                    description: `Verified JWT active for ${u.org_id} (${u.role})`,
                    tone: "success",
                  });
                  setLoginPassword("");
                  setLoginModalOpen(false);
                })
                .catch((err: Error) => {
                  toast({ title: signupMode ? "Sign-up failed" : "Sign-in failed", description: err.message, tone: "error" });
                })
                .finally(() => setLoginBusy(false));
            }}
          >
            {signupMode ? "Create account" : "Sign in"}
          </Button>
          <button
            type="button"
            onClick={() => setSignupMode((m) => !m)}
            className="w-full text-center text-[11px] text-[var(--brand)] hover:underline"
          >
            {signupMode ? "Already have an account? Sign in" : "New organization? Create an account"}
          </button>
        </div>
      </Modal>
    </div>
  );
}
