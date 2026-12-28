"use client";

import React, { Suspense } from "react";
import { AppShell } from "@/components/AppShell";
import { ReportsView } from "@/components/ReportsView";
import { SkeletonRows } from "@/components/ui";

export default function ReportsPage() {
  return (
    <AppShell
      title="Trade analytics & reports"
      subtitle="Interactive multi-chart intelligence fed by live UN Comtrade, tariff schedules, landed-cost models & orders"
      activeSection="reports"
    >
      <Suspense fallback={<SkeletonRows rows={6} />}>
        <ReportsView />
      </Suspense>
    </AppShell>
  );
}
