import React, { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Copy,
  Database,
  Download,
  MessageSquarePlus,
  RefreshCw,
  Send,
  Sparkles,
} from "lucide-react";
import { apiFetch, apiStreamText } from "../lib/apiClient";
import type { AIResponseMetadata, CopilotStructuredOutput } from "../types/api";
import { Badge, Card, PageHeader } from "../components/ui/Primitives";
import { StructuredAIResponse } from "../components/ai/StructuredAIResponse";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  structured?: CopilotStructuredOutput;
  metadata?: AIResponseMetadata;
  routedAgent?: string;
}

const SUGGESTED_QUESTIONS = [
  "What is our current financial position?",
  "Show our top expenses and budget variances.",
  "Which invoices are overdue or duplicated?",
  "Analyze our cash flow and runway.",
  "Investigate unusual or flagged transactions.",
  "Explain our operating profit and gross margin.",
];

export function CopilotPage() {
  const queryClient = useQueryClient();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [mode, setMode] = useState<"structured" | "stream" | "sql">("structured");
  const [streaming, setStreaming] = useState(false);
  const [loadingSession, setLoadingSession] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [sqlResult, setSqlResult] = useState<{
    validated_sql: string;
    rows: Array<Record<string, unknown>>;
    explanation: string;
  } | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const conversationsQuery = useQuery({
    queryKey: ["ai-conversations"],
    queryFn: () =>
      apiFetch<{
        conversations: Array<{ conversation_id: string; title: string; created_at: string }>;
      }>("/api/v1/ai/conversations"),
  });

  const chatMutation = useMutation({
    mutationFn: (query: string) =>
      apiFetch<{
        conversation_id: string;
        routed_to: { agent_id: string; reasoning: string };
        agent_id: string;
        output: CopilotStructuredOutput;
        metadata: AIResponseMetadata;
      }>("/api/v1/ai/chat", {
        method: "POST",
        body: JSON.stringify({ query, conversation_id: conversationId }),
      }),
    onSuccess: (data) => {
      setConversationId(data.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          id: `${Date.now()}-ai`,
          role: "assistant",
          text: data.output.summary ?? "",
          structured: data.output,
          metadata: data.metadata,
          routedAgent: data.agent_id,
        },
      ]);
      void queryClient.invalidateQueries({ queryKey: ["ai-conversations"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : "Copilot request failed.");
    },
  });

  const sqlMutation = useMutation({
    mutationFn: (question: string) =>
      apiFetch<{
        validated_sql: string;
        rows: Array<Record<string, unknown>>;
        explanation: string;
      }>("/api/v1/ai/sql", {
        method: "POST",
        body: JSON.stringify({ question, max_rows: 25 }),
      }),
    onSuccess: (data) => {
      setSqlResult(data);
      setMessages((prev) => [
        ...prev,
        {
          id: `${Date.now()}-sql`,
          role: "assistant",
          text: `${data.explanation}\n\nSQL: ${data.validated_sql}\nRows returned: ${data.rows.length}`,
          routedAgent: "financial_sql",
        },
      ]);
    },
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : "Financial SQL query failed.");
    },
  });

  const sendPrompt = async (promptText?: string) => {
    const query = (promptText ?? input).trim();
    if (!query) return;
    setErrorMsg(null);
    setSqlResult(null);
    setInput("");

    setMessages((prev) => [
      ...prev,
      { id: `${Date.now()}-u`, role: "user", text: query },
    ]);

    if (mode === "sql") {
      sqlMutation.mutate(query);
      return;
    }

    if (mode === "stream") {
      setStreaming(true);
      const msgId = `${Date.now()}-stream`;
      setMessages((prev) => [
        ...prev,
        { id: msgId, role: "assistant", text: "", routedAgent: "ai_finance_copilot" },
      ]);
      abortRef.current = new AbortController();
      try {
        await apiStreamText(
          "/api/v1/ai/chat/stream",
          { query },
          (chunk) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === msgId ? { ...m, text: m.text + chunk } : m)),
            );
          },
          abortRef.current.signal,
        );
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Streaming failed.");
      } finally {
        setStreaming(false);
      }
      return;
    }

    chatMutation.mutate(query);
  };

  const loadConversation = async (id: string) => {
    setConversationId(id);
    setErrorMsg(null);
    setSqlResult(null);
    setLoadingSession(true);
    try {
      const detail = await apiFetch<{
        conversation_id: string;
        title: string;
        messages: ChatMessage[];
      }>(`/api/v1/ai/conversations/${encodeURIComponent(id)}`);
      setMessages(detail.messages ?? []);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load conversation history.");
    } finally {
      setLoadingSession(false);
    }
  };

  const regenerateLast = () => {
    const lastUser = [...messages].reverse().find((m) => m.role === "user");
    if (lastUser) void sendPrompt(lastUser.text);
  };

  const exportConversation = () => {
    const blob = new Blob([JSON.stringify(messages, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `finpilot-copilot-${conversationId ?? "session"}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="AI Finance Copilot"
        subtitle="Multi-turn Gemini conversational intelligence grounded in verified ledger & SQL data"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Copilot response mode"
              value={mode}
              onChange={(e) => setMode(e.target.value as "structured" | "stream" | "sql")}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium dark:border-slate-700 dark:bg-slate-900"
            >
              <option value="structured">Structured Multi-Agent</option>
              <option value="stream">Streaming Text</option>
              <option value="sql">Natural Language SQL</option>
            </select>
            <button
              type="button"
              onClick={exportConversation}
              disabled={messages.length === 0}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900"
            >
              <Download className="h-3.5 w-3.5" /> Export
            </button>
          </div>
        }
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-4">
        {/* Conversation Sidebar */}
        <Card className="p-4 lg:col-span-1">
          <button
            type="button"
            onClick={() => {
              setMessages([]);
              setConversationId(null);
              setSqlResult(null);
              setErrorMsg(null);
            }}
            className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-cold-dark px-3 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-brand-hover"
          >
            <MessageSquarePlus className="h-4 w-4" /> New Conversation
          </button>

          <div className="mt-4 text-xs font-semibold uppercase tracking-wider text-smoke dark:text-slate-400">
            Recent Sessions
          </div>
          <div className="mt-2 space-y-1.5">
            {(conversationsQuery.data?.conversations ?? []).length === 0 ? (
              <p className="text-xs text-smoke dark:text-slate-400">No saved conversations yet.</p>
            ) : (
              conversationsQuery.data?.conversations.map((c) => (
                <button
                  key={c.conversation_id}
                  type="button"
                  onClick={() => void loadConversation(c.conversation_id)}
                  className={`w-full rounded-lg border px-2.5 py-2 text-left text-xs transition ${
                    conversationId === c.conversation_id
                      ? "border-brand bg-periwinkle/25 dark:bg-indigo-950/50"
                      : "border-slate-200 hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800/60"
                  }`}
                >
                  <div className="truncate font-medium text-slate-800 dark:text-slate-200">
                    {c.title}
                  </div>
                  <div className="mt-0.5 text-[10px] text-slate-500">{c.conversation_id}</div>
                </button>
              ))
            )}
          </div>
        </Card>

        {/* Main Chat Area */}
        <Card className="flex min-h-[560px] flex-col p-4 lg:col-span-3">
          {loadingSession ? (
            <div className="flex flex-1 items-center justify-center py-8 text-xs text-smoke dark:text-slate-400">
              Loading saved conversation...
            </div>
          ) : messages.length === 0 ? (
            <div className="flex flex-1 flex-col items-center justify-center py-8 text-center">
              <Sparkles className="h-8 w-8 text-brand dark:text-indigo-400" />
              <h2 className="mt-3 text-base font-semibold text-slate-900 dark:text-white">
                Ask FinPilot AI anything about your business finances
              </h2>
              <p className="mt-1 max-w-md text-xs text-slate-500">
                FinPilot routes questions to 33 specialist Gemini agents backed by deterministic
                calculations and validated SQL queries.
              </p>
              <div className="mt-5 grid w-full max-w-2xl grid-cols-1 gap-2 sm:grid-cols-2">
                {SUGGESTED_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => void sendPrompt(q)}
                    className="rounded-lg border border-divider bg-mist px-3 py-2 text-left text-xs font-medium text-ink hover:border-indigo-400 hover:bg-canvas dark:border-slate-800 dark:bg-slate-950 dark:text-slate-300"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="flex-1 space-y-4 overflow-y-auto pr-1">
              {messages.map((m) => (
                <div
                  key={m.id}
                  className={`rounded-xl border p-4 ${
                    m.role === "user"
                      ? "ml-auto max-w-2xl border-periwinkle bg-periwinkle/25 dark:border-indigo-900 dark:bg-indigo-950/40"
                      : "border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900"
                  }`}
                >
                  <div className="mb-2 flex items-center justify-between">
                    <Badge variant={m.role === "user" ? "info" : "neutral"}>
                      {m.role === "user" ? "You" : m.routedAgent ?? "FinPilot AI"}
                    </Badge>
                    {m.role === "assistant" && (
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          aria-label="Copy response"
                          onClick={() =>
                            void navigator.clipboard?.writeText(
                              m.structured ? JSON.stringify(m.structured, null, 2) : m.text,
                            )
                          }
                          className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800"
                        >
                          <Copy className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          aria-label="Regenerate response"
                          onClick={regenerateLast}
                          className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800"
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    )}
                  </div>
                  {m.role === "user" ? (
                    <p className="text-sm text-slate-900 dark:text-white">{m.text}</p>
                  ) : (
                    <StructuredAIResponse
                      output={m.structured ?? m.text}
                      metadata={m.metadata}
                      routedAgent={m.routedAgent}
                    />
                  )}
                </div>
              ))}
              {(chatMutation.isPending || sqlMutation.isPending) && (
                <div className="rounded-xl border border-simplicity bg-coconut/60 px-4 py-3 text-xs font-medium text-cold-dark dark:border-slate-800 dark:bg-slate-800/50 dark:text-slate-300">
                  Analyzing verified financial records with FinPilot Gemini agents...
                </div>
              )}
            </div>
          )}

          {sqlResult && sqlResult.rows.length > 0 && (
            <div className="mt-3 overflow-x-auto rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-700 dark:text-slate-300">
                <Database className="h-3.5 w-3.5 text-brand" /> Validated SQL Results
              </div>
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800">
                    {Object.keys(sqlResult.rows[0]).map((col) => (
                      <th key={col} className="px-2 py-1 font-semibold">
                        {col}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {sqlResult.rows.map((row, idx) => (
                    <tr key={idx} className="border-b border-slate-100 dark:border-slate-800/50">
                      {Object.values(row).map((val, cidx) => (
                        <td key={cidx} className="px-2 py-1 tabular-nums">
                          {String(val ?? "")}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {errorMsg && (
            <div
              role="alert"
              className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300"
            >
              {errorMsg}
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void sendPrompt();
            }}
            className="mt-4 flex gap-2 border-t border-slate-200 pt-3 dark:border-slate-800"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={
                mode === "sql"
                  ? "Ask a financial data question (e.g. Show all flagged expenses)..."
                  : "Ask FinPilot AI Copilot..."
              }
              className="flex-1 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm focus:border-brand focus:outline-none dark:border-slate-700 dark:bg-slate-950"
            />
            <button
              type="submit"
              disabled={chatMutation.isPending || sqlMutation.isPending || streaming}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-cold-dark px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-hover disabled:opacity-60"
            >
              <Send className="h-4 w-4" />
              {chatMutation.isPending || sqlMutation.isPending || streaming ? "Running..." : "Send"}
            </button>
          </form>
        </Card>
      </div>
    </div>
  );
}
