"use client";

import React, { createContext, Suspense, useContext, useEffect, useState } from "react";
import { QueryClient, QueryClientProvider, useMutation, useQuery } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { ToastProvider } from "@/components/ui/Toast";
import { api, getStoredBearerToken, SESSION_EXPIRED_EVENT, setActorContext, setBearerToken } from "@/lib/api";
import type { AuthSessionUser, FinancialPerspective, OrganizationSummary } from "@/lib/types";

export type ThemeMode = "light" | "dark";
export type AccentName = "teal" | "indigo" | "emerald" | "amber" | "slate";

interface WorkspaceState {
  hsCode: string;
  setHsCode: (v: string) => void;
  originCountry: string;
  setOriginCountry: (v: string) => void;
  destCountry: string;
  setDestCountry: (v: string) => void;
  perspective: FinancialPerspective;
  setPerspective: (v: string) => void;
  actorOrg: string;
  setActorOrg: (v: string, orgMeta?: OrganizationSummary) => void;
  currency: string;
  setCurrency: (v: string) => void;
  theme: ThemeMode;
  setTheme: (t: ThemeMode) => void;
  accent: AccentName;
  setAccent: (a: AccentName) => void;
  drawerCountryIso: string | null;
  openCountryDrawer: (iso2: string) => void;
  closeCountryDrawer: () => void;
  authUser: AuthSessionUser | null;
  /** True with a signed-in account, or in local dev-auth mode (NEXT_PUBLIC_DEV_AUTH=1). */
  isAuthenticated: boolean;
  loginWithAccount: (email: string, password: string) => Promise<AuthSessionUser>;
  registerWithAccount: (payload: Parameters<typeof api.registerAccount>[0]) => Promise<AuthSessionUser>;
  acceptInvitation: (payload: Parameters<typeof api.acceptInvitation>[0]) => Promise<AuthSessionUser>;
  logoutAccount: () => void;
}

const WorkspaceContext = createContext<WorkspaceState | null>(null);

const DEV_AUTH = process.env.NEXT_PUBLIC_DEV_AUTH === "1";

function WorkspaceProviderInner({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const [hsCodeFallback, setHsCodeState] = useState("850152");
  const [originFallback, setOriginState] = useState("IN");
  const [destFallback, setDestState] = useState("GB");
  const [perspectiveFallback, setPerspectiveState] = useState<FinancialPerspective>("exporter");
  const [actorOrgFallback, setActorOrgState] = useState("comp_in_kovai_motors|exporter");
  const [currencyFallback, setCurrencyState] = useState("USD");

  const hsCode = searchParams.get("hs") || hsCodeFallback;
  const originCountry = searchParams.get("origin") || originFallback;
  const destCountry = searchParams.get("dest") || destFallback;
  const perspective = (searchParams.get("role") as FinancialPerspective) || perspectiveFallback;
  const actorOrg = searchParams.get("org") || actorOrgFallback;
  const currency = searchParams.get("currency") || currencyFallback;

  const [theme, setThemeState] = useState<ThemeMode>("light");
  const [accent, setAccentState] = useState<AccentName>("teal");
  const [drawerCountryIso, setDrawerCountryIso] = useState<string | null>(null);
  const [authUser, setAuthUser] = useState<AuthSessionUser | null>(null);

  const prefQuery = useQuery({
    queryKey: ["user-preferences", actorOrg],
    queryFn: api.getPreferences,
    enabled: Boolean(authUser) || DEV_AUTH,
  });

  const prefMutation = useMutation({
    mutationFn: api.updatePreferences,
  });

  const activeTheme: ThemeMode = prefQuery.data?.theme ?? theme;
  const activeAccent: AccentName = prefQuery.data?.accent ?? accent;

  useEffect(() => {
    if (authUser || !DEV_AUTH) return;
    const [orgId, role] = actorOrg.split("|");
    if (orgId && role) {
      setActorContext(orgId, role);
      let cancelled = false;
      void api
        .issueAuthToken({ org_id: orgId, role })
        .then((res) => {
          if (!cancelled && res?.access_token) setBearerToken(res.access_token);
        })
        .catch(() => {
          // Strict mode may disallow dev token endpoint; bearer header remains if provided externally
        });
      return () => {
        cancelled = true;
      };
    }
  }, [actorOrg, authUser]);

  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute("data-theme", activeTheme);
    root.setAttribute("data-accent", activeAccent);
  }, [activeTheme, activeAccent]);

  const syncUrl = (updates: Record<string, string>) => {
    const params = new URLSearchParams(searchParams.toString());
    const merged: Record<string, string> = {
      hs: hsCode,
      origin: originCountry,
      dest: destCountry,
      role: perspective,
      currency,
      org: actorOrg,
      ...updates,
    };
    for (const [k, v] of Object.entries(merged)) {
      if (v) params.set(k, v);
      else params.delete(k);
    }
    router.replace(`${pathname}?${params.toString()}`, { scroll: false });
  };

  const startSession = (res: Awaited<ReturnType<typeof api.loginAccount>>) => {
    setAuthUser(res.user);
    setActorContext(res.user.org_id, res.user.role, res.user.id);
    setBearerToken(res.access_token);
    const nextOrgVal = `${res.user.org_id}|${res.user.role}`;
    setActorOrgState(nextOrgVal);
    const mappedRole: FinancialPerspective = res.user.role === "importer" ? "importer" : "exporter";
    setPerspectiveState(mappedRole);
    syncUrl({ org: nextOrgVal, role: mappedRole });
    return res.user;
  };

  // Restore the session after a reload, keep it fresh, and sign out cleanly when the server rejects the token.
  const startSessionRef = React.useRef(startSession);
  useEffect(() => {
    startSessionRef.current = startSession;
  });
  useEffect(() => {
    if (DEV_AUTH) return;
    const stored = getStoredBearerToken();
    if (stored) {
      setBearerToken(stored);
      api
        .refreshSession()
        .then((res) => startSessionRef.current(res))
        .catch(() => setBearerToken(null));
    }
    const onExpired = () => {
      setAuthUser(null);
      setBearerToken(null);
    };
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
  }, []);

  useEffect(() => {
    if (!authUser || DEV_AUTH) return;
    const id = window.setInterval(() => {
      api
        .refreshSession()
        .then((res) => setBearerToken(res.access_token))
        .catch(() => undefined);
    }, 40 * 60 * 1000); // tokens last 60 minutes
    return () => window.clearInterval(id);
  }, [authUser]);

  const setHsCode = (v: string) => {
    setHsCodeState(v);
    syncUrl({ hs: v });
  };
  const setOriginCountry = (v: string) => {
    setOriginState(v);
    syncUrl({ origin: v });
  };
  const setDestCountry = (v: string) => {
    setDestState(v);
    syncUrl({ dest: v });
  };
  const setPerspective = (v: string) => {
    setPerspectiveState(v as FinancialPerspective);
    syncUrl({ role: v });
  };
  const setActorOrg = (v: string, orgMeta?: OrganizationSummary) => {
    setActorOrgState(v);
    const updates: Record<string, string> = { org: v };
    if (orgMeta) {
      if (orgMeta.country_iso2) {
        setOriginState(orgMeta.country_iso2);
        updates.origin = orgMeta.country_iso2;
      }
      if (orgMeta.default_hs_code) {
        setHsCodeState(orgMeta.default_hs_code);
        updates.hs = orgMeta.default_hs_code;
      }
      if (orgMeta.default_destination_iso2) {
        setDestState(orgMeta.default_destination_iso2);
        updates.dest = orgMeta.default_destination_iso2;
      }
      const mappedRole: FinancialPerspective =
        orgMeta.role === "importer"
          ? "importer"
          : orgMeta.role === "distributor"
          ? "distributor"
          : "exporter";
      setPerspectiveState(mappedRole);
      updates.role = mappedRole;
    }
    syncUrl(updates);
  };
  const setCurrency = (v: string) => {
    setCurrencyState(v);
    syncUrl({ currency: v });
  };

  const saveThemePrefs = (nextTheme: ThemeMode, nextAccent: AccentName) => {
    const orgId = actorOrg.split("|")[0] || "default";
    prefMutation.mutate({
      tenant_id: orgId,
      theme: nextTheme,
      accent: nextAccent,
      density: "comfortable",
      default_hs_code: hsCode,
      default_currency: currency,
    });
  };

  const setTheme = (t: ThemeMode) => {
    setThemeState(t);
    document.documentElement.setAttribute("data-theme", t);
    saveThemePrefs(t, activeAccent);
  };

  const setAccent = (a: AccentName) => {
    setAccentState(a);
    document.documentElement.setAttribute("data-accent", a);
    saveThemePrefs(activeTheme, a);
  };

  return (
    <WorkspaceContext.Provider
      value={{
        hsCode,
        setHsCode,
        originCountry,
        setOriginCountry,
        destCountry,
        setDestCountry,
        perspective,
        setPerspective,
        actorOrg,
        setActorOrg,
        currency,
        setCurrency,
        theme: activeTheme,
        setTheme,
        accent: activeAccent,
        setAccent,
        drawerCountryIso,
        openCountryDrawer: (iso2) => setDrawerCountryIso(iso2.toUpperCase()),
        closeCountryDrawer: () => setDrawerCountryIso(null),
        authUser,
        isAuthenticated: Boolean(authUser) || DEV_AUTH,
        loginWithAccount: async (email, password) => startSession(await api.loginAccount({ email, password })),
        registerWithAccount: async (payload) => startSession(await api.registerAccount(payload)),
        acceptInvitation: async (payload) => startSession(await api.acceptInvitation(payload)),
        logoutAccount: () => {
          void api.logoutSession().catch(() => undefined); // revoke server-side, then clear locally
          setAuthUser(null);
          setBearerToken(null);
        },
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 60_000,
            retry: 1,
            refetchOnWindowFocus: false,
          },
        },
      })
  );

  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <Suspense fallback={null}>
          <WorkspaceProviderInner>{children}</WorkspaceProviderInner>
        </Suspense>
      </ToastProvider>
    </QueryClientProvider>
  );
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error("useWorkspace must be used inside Providers");
  return ctx;
}
