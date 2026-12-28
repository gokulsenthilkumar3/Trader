"use client";

import React, { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useWorkspace } from "@/components/Providers";
import {
  Badge,
  Button,
  DataColumn,
  DataTable,
  EmptyState,
  Panel,
  SkeletonRows,
  inputClass,
} from "@/components/ui";
import { api } from "@/lib/api";
import { BookOpen, Send, Sparkles } from "lucide-react";

/** The advisor marks key figures as **bold**; show them that way instead of printing the marks. */
function withBold(text: string): React.ReactNode[] {
  return text.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part));
}

export function AdvisorTab() {
  const { hsCode, originCountry, perspective, actorOrg } = useWorkspace();
  const [question, setQuestion] = useState("");
  const activeOrgId = actorOrg.split("|")[0];

  const metadataQuery = useQuery({
    queryKey: ["reference-metadata-advisor", hsCode, originCountry, activeOrgId, perspective],
    queryFn: () =>
      api.getReferenceMetadata({
        hs_code: hsCode,
        origin: originCountry,
        org_id: activeOrgId,
        perspective,
      }),
  });

  const advisorPrompts = useMemo(
    () => metadataQuery.data?.advisor_prompts ?? [],
    [metadataQuery.data?.advisor_prompts]
  );

  const askMutation = useMutation({
    mutationFn: api.askAdvisor,
  });

  const runPrompt = (promptText: string, overrideHs?: string) => {
    setQuestion(promptText);
    askMutation.mutate({
      question: promptText,
      origin_country: originCountry,
      hs_code: overrideHs ?? hsCode,
      perspective,
      org_id: activeOrgId,
    });
  };

  const citedRows = useMemo(() => askMutation.data?.cited_records ?? [], [askMutation.data?.cited_records]);
  const citedColumns = useMemo<DataColumn<Record<string, unknown>>[]>(() => {
    if (citedRows.length === 0) return [];
    return Object.keys(citedRows[0]).map((col) => ({
      key: col,
      header: col.replace(/_/g, " "),
      render: (r) => <span className="num text-[12px] text-[var(--ink)]">{String(r[col] ?? "—")}</span>,
      exportValue: (r) => {
        const val = r[col];
        return typeof val === "number" ? val : String(val ?? "");
      },
    }));
  }, [citedRows]);

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      <div className="lg:col-span-5 space-y-5">
        <Panel
          title="Trade research workspace"
          subtitle={`Tailored for ${perspective.replace(/_/g, " ")} on HS ${hsCode} from ${originCountry}`}
        >
          <div className="space-y-3">
            <textarea
              rows={4}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={`Ask about tariffs, landed margins, buyer segments, CBAM, or schemes for HS ${hsCode} from ${originCountry}…`}
              className={`${inputClass} resize-y`}
            />
            <div className="flex items-center justify-between">
              <button
                type="button"
                onClick={() => setQuestion("")}
                className="text-[12px] text-[var(--muted)] hover:text-[var(--ink)]"
              >
                Clear
              </button>
              <Button
                variant="primary"
                loading={askMutation.isPending}
                disabled={question.trim().length < 3}
                onClick={() => runPrompt(question)}
              >
                <Send className="h-3.5 w-3.5" />
                Run analysis
              </Button>
            </div>
          </div>

          <div className="mt-5 border-t border-[var(--line)] pt-4">
            <div className="mb-2 flex items-center gap-1.5 text-[12px] font-semibold text-[var(--muted)]">
              <Sparkles className="h-3.5 w-3.5 text-[#E8A33D]" />
              Suggestions for {activeOrgId} · HS {hsCode}
            </div>
            {metadataQuery.isLoading ? (
              <SkeletonRows rows={3} />
            ) : (
              <div className="space-y-2">
                {advisorPrompts.map((item) => (
                  <button
                    key={item.hs_code}
                    type="button"
                    onClick={() => runPrompt(item.prompt, item.hs_code)}
                    className="w-full rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/55 px-3.5 py-2.5 text-left text-[12.5px] text-[var(--ink)] transition hover:border-[var(--brand)] hover:bg-[var(--surface)]"
                  >
                    <span className="mr-2 font-semibold text-[var(--brand)]">HS {item.hs_code}</span>
                    <span>{item.prompt}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </Panel>
      </div>

      <div className="lg:col-span-7">
        <Panel
          title="Evidence & briefing note"
          subtitle="Deterministic briefing backed by live UN Comtrade flows, tariffs & trade schemes"
        >
          {askMutation.isError && (
            <div className="mb-4 flex items-center justify-between rounded-xl border border-[#D6564A]/35 bg-[#D6564A]/10 px-4 py-3 text-[13px] text-[#B83B30]">
              <span>{(askMutation.error as Error).message}</span>
              <Button size="sm" onClick={() => runPrompt(question)}>
                Retry
              </Button>
            </div>
          )}

          {askMutation.isPending ? (
            <SkeletonRows rows={5} />
          ) : askMutation.data ? (
            <div className="space-y-5">
              <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)]/45 p-4">
                <div className="mb-2 flex items-center justify-between gap-2">
                  <Badge tone="blue">
                    <BookOpen className="h-3 w-3" />
                    Database-grounded briefing
                  </Badge>
                </div>
                <div className="whitespace-pre-line text-[13.5px] leading-6 text-[var(--ink)]">
                  {withBold(askMutation.data.answer)}
                </div>
              </div>

              {askMutation.data.recommended_next_actions.length > 0 && (
                <div>
                  <h3 className="text-[14px] font-semibold text-[var(--ink)]">Recommended actions</h3>
                  <ul className="mt-2 space-y-1.5 text-[13px] text-[var(--ink)]">
                    {askMutation.data.recommended_next_actions.map((act, i) => (
                      <li key={i} className="rounded-lg bg-[var(--surface-2)]/55 px-3 py-2">
                        • {act}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {citedRows.length > 0 && (
                <div>
                  <h3 className="mb-2 text-[14px] font-semibold text-[var(--ink)]">Cited database records</h3>
                  <DataTable
                    data={citedRows}
                    columns={citedColumns}
                    rowKey={(r) => String(r.iso2 ?? Math.random())}
                    exportTitle={`Advisor Citations HS ${hsCode}`}
                  />
                </div>
              )}

              <div className="text-[11.5px] text-[var(--muted)]">{askMutation.data.grounding_note}</div>
            </div>
          ) : (
            <EmptyState
              icon={<BookOpen className="h-8 w-8" />}
              title="Ready for trade analysis"
              description="Type your question in the empty prompt box on the left or click a product/tenant suggestion."
            />
          )}
        </Panel>
      </div>
    </div>
  );
}
