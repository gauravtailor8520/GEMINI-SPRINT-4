import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Play, Wrench } from "lucide-react";
import { apiFetch } from "../lib/apiClient";
import type {
  AIResponseMetadata,
  AgentExecutionLog,
  AgentSummary,
  CopilotStructuredOutput,
} from "../types/api";
import {
  Badge,
  Card,
  ErrorState,
  LoadingState,
  PageHeader,
} from "../components/ui/Primitives";
import { StructuredAIResponse } from "../components/ai/StructuredAIResponse";

export function AgentsPage() {
  const queryClient = useQueryClient();
  const [domainFilter, setDomainFilter] = useState("all");
  const [selectedAgent, setSelectedAgent] = useState<AgentSummary | null>(null);
  const [queryInput, setQueryInput] = useState("Provide an executive assessment using verified data.");

  const agentsQuery = useQuery({
    queryKey: ["agents-catalog"],
    queryFn: () => apiFetch<{ count: number; agents: AgentSummary[] }>("/api/v1/agents"),
  });

  const execLogsQuery = useQuery({
    queryKey: ["agent-executions"],
    queryFn: () =>
      apiFetch<{ executions: AgentExecutionLog[] }>("/api/v1/agents/executions?limit=25"),
  });

  const runMutation = useMutation({
    mutationFn: ({ agentId, query }: { agentId: string; query: string }) =>
      apiFetch<{
        agent_id: string;
        display_name: string;
        output: CopilotStructuredOutput;
        metadata: AIResponseMetadata;
      }>(`/api/v1/agents/${agentId}/execute`, {
        method: "POST",
        body: JSON.stringify({
          payload:
            agentId === "document_intelligence"
              ? { document_type: "invoice", instructions: query }
              : { query },
        }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["agent-executions"] });
    },
  });

  const domains = useMemo(() => {
    const set = new Set((agentsQuery.data?.agents ?? []).map((a) => a.domain));
    return ["all", ...Array.from(set)];
  }, [agentsQuery.data]);

  const filteredAgents = useMemo(() => {
    const list = agentsQuery.data?.agents ?? [];
    if (domainFilter === "all") return list;
    return list.filter((a) => a.domain === domainFilter);
  }, [agentsQuery.data, domainFilter]);

  if (agentsQuery.isLoading) return <LoadingState message="Loading AI Agents Workspace..." />;
  if (agentsQuery.isError) return <ErrorState error={agentsQuery.error} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Agents Workspace"
        subtitle={`${agentsQuery.data?.count ?? 0} specialized Gemini-powered agents with strict tool permissions`}
        actions={
          <select
            aria-label="Filter agents by domain"
            value={domainFilter}
            onChange={(e) => setDomainFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium dark:border-slate-700 dark:bg-slate-900"
          >
            {domains.map((d) => (
              <option key={d} value={d}>
                Domain: {d.replace(/_/g, " ")}
              </option>
            ))}
          </select>
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Agent Cards */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:col-span-2">
          {filteredAgents.map((agent) => {
            const lastRun = (execLogsQuery.data?.executions ?? []).find(
              (e) => e.agent_id === agent.agent_id,
            );
            const active = selectedAgent?.agent_id === agent.agent_id;
            return (
              <Card
                key={agent.agent_id}
                className={`cursor-pointer p-4 transition ${
                  active ? "ring-2 ring-brand" : "hover:border-indigo-300"
                }`}
              >
                <div onClick={() => setSelectedAgent(agent)} className="space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Bot className="h-4 w-4 text-brand dark:text-indigo-400" />
                      <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                        {agent.display_name}
                      </h3>
                    </div>
                    <Badge variant="info">{agent.domain}</Badge>
                  </div>
                  <p className="text-xs text-slate-600 dark:text-slate-400">{agent.description}</p>
                  <div className="flex items-center justify-between pt-1 text-[11px] text-slate-500">
                    <span>{agent.permitted_tools.length} approved tools</span>
                    <span>
                      {lastRun ? `Last: ${lastRun.status} (${lastRun.total_tokens} tok)` : "Ready"}
                    </span>
                  </div>
                </div>
              </Card>
            );
          })}
        </div>

        {/* Detail & Execution Panel */}
        <Card className="h-fit p-5 lg:sticky lg:top-20">
          {selectedAgent ? (
            <div className="space-y-4">
              <div>
                <Badge variant="info">{selectedAgent.domain}</Badge>
                <h2 className="mt-2 text-base font-semibold text-slate-900 dark:text-white">
                  {selectedAgent.display_name}
                </h2>
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                  {selectedAgent.description}
                </p>
              </div>

              <div>
                <div className="mb-1.5 flex items-center gap-1 text-xs font-semibold text-slate-700 dark:text-slate-300">
                  <Wrench className="h-3.5 w-3.5" /> Authorized Tools
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {selectedAgent.permitted_tools.length === 0 ? (
                    <Badge>Schema-only extraction</Badge>
                  ) : (
                    selectedAgent.permitted_tools.map((t) => (
                      <Badge key={t} variant="neutral">
                        {t}
                      </Badge>
                    ))
                  )}
                </div>
              </div>

              <div className="space-y-2 border-t border-slate-200 pt-3 dark:border-slate-800">
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Execute Agent Task
                </label>
                <textarea
                  rows={3}
                  value={queryInput}
                  onChange={(e) => setQueryInput(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white p-2.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                />
                <button
                  type="button"
                  disabled={runMutation.isPending}
                  onClick={() =>
                    runMutation.mutate({ agentId: selectedAgent.agent_id, query: queryInput })
                  }
                  className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-brand px-3 py-2 text-xs font-semibold text-white hover:bg-brand-hover disabled:opacity-60"
                >
                  <Play className="h-3.5 w-3.5" />
                  {runMutation.isPending ? "Executing via Gemini..." : "Run Agent"}
                </button>
              </div>

              {runMutation.isError && (
                <ErrorState error={runMutation.error} />
              )}

              {runMutation.data && (
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950">
                  <StructuredAIResponse
                    output={runMutation.data.output}
                    metadata={runMutation.data.metadata}
                    routedAgent={runMutation.data.agent_id}
                  />
                </div>
              )}
            </div>
          ) : (
            <div className="py-10 text-center text-xs text-slate-500">
              Select any specialist agent card to inspect its authorized tools, recent runs, and
              execute live analysis.
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
