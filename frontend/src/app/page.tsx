"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  BarChart3,
  BookOpen,
  Cpu,
  FileText,
  LogOut,
  Menu,
  MessageSquarePlus,
  Paperclip,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { LoginModal } from "@/components/LoginModal";
import { MessageBubble } from "@/components/MessageBubble";
import {
  api,
  clearSession,
  formatDateShort,
  formatInr,
  formatTokens,
  formatUsd,
  getStoredSession,
  saveSession,
} from "@/lib/api";
import type {
  ChatMessage,
  CitationItem,
  ConversationSummary,
  SentimentType,
  User,
} from "@/lib/types";

const STARTER_PROMPTS = [
  "Who founded Alumnx AI Labs and what is their mission?",
  "What AI programs and cohorts does Alumnx offer?",
  "Tell me about the FDE Talent Hunt deadline and process",
  "Find AI Engineer jobs on Alumnx",
];

export default function ChatPage() {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [loginLoading, setLoginLoading] = useState(false);
  const [loginError, setLoginError] = useState<string | null>(null);

  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [activeConv, setActiveConv] = useState<ConversationSummary | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loadingMessages, setLoadingMessages] = useState(false);

  const [inputText, setInputText] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [sending, setSending] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [activeCitation, setActiveCitation] = useState<CitationItem | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  const loadConversations = useCallback(async (authToken: string, query = "") => {
    try {
      const list = await api.listConversations(authToken, query);
      setConversations(list);
      return list;
    } catch {
      return [];
    }
  }, []);

  const loadConversationMessages = useCallback(async (authToken: string, convId: string) => {
    setLoadingMessages(true);
    setChatError(null);
    try {
      const res = await api.getConversationMessages(authToken, convId);
      setActiveConvId(convId);
      setActiveConv(res.conversation);
      setMessages(res.messages);
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "Failed to load conversation.");
    } finally {
      setLoadingMessages(false);
    }
  }, []);

  useEffect(() => {
    const stored = getStoredSession();
    if (!stored.token || !stored.user) {
      setAuthReady(true);
      return;
    }
    api
      .getMe(stored.token)
      .then(async (verifiedUser) => {
        setToken(stored.token);
        setUser(verifiedUser);
        saveSession(stored.token!, verifiedUser);
        const list = await loadConversations(stored.token!);
        if (list.length > 0) {
          await loadConversationMessages(stored.token!, list[0].id);
        }
      })
      .catch(() => {
        clearSession();
      })
      .finally(() => setAuthReady(true));
  }, [loadConversations, loadConversationMessages]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  useEffect(() => {
    if (!token) return;
    const handle = setTimeout(() => {
      loadConversations(token, searchQuery);
    }, 220);
    return () => clearTimeout(handle);
  }, [token, searchQuery, loadConversations]);

  const handleLogin = async (email: string, name: string) => {
    setLoginLoading(true);
    setLoginError(null);
    try {
      const res = await api.login(email, name);
      saveSession(res.access_token, res.user);
      setToken(res.access_token);
      setUser(res.user);
      const list = await loadConversations(res.access_token);
      if (list.length > 0) {
        await loadConversationMessages(res.access_token, list[0].id);
      } else {
        setActiveConvId(null);
        setActiveConv(null);
        setMessages([]);
      }
    } catch (err) {
      setLoginError(err instanceof Error ? err.message : "Could not sign in.");
    } finally {
      setLoginLoading(false);
    }
  };

  const handleLogout = () => {
    clearSession();
    setToken(null);
    setUser(null);
    setConversations([]);
    setActiveConvId(null);
    setActiveConv(null);
    setMessages([]);
  };

  const handleNewChat = () => {
    setActiveConvId(null);
    setActiveConv(null);
    setMessages([]);
    setSelectedFile(null);
    setChatError(null);
    setSidebarOpen(false);
  };

  const handleDeleteConversation = async (e: React.MouseEvent, convId: string) => {
    e.stopPropagation();
    if (!token) return;
    try {
      await api.deleteConversation(token, convId);
      const remaining = await loadConversations(token, searchQuery);
      if (activeConvId === convId) {
        if (remaining.length > 0) {
          await loadConversationMessages(token, remaining[0].id);
        } else {
          handleNewChat();
        }
      }
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "Could not delete chat.");
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const lower = file.name.toLowerCase();
    if (!lower.endsWith(".pdf") && !lower.endsWith(".docx")) {
      setChatError("Please upload a PDF or DOCX resume file.");
      e.target.value = "";
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setChatError("Resume exceeds the 5 MB limit.");
      e.target.value = "";
      return;
    }
    setChatError(null);
    setSelectedFile(file);
    e.target.value = "";
  };

  const handleSend = async (overrideText?: string) => {
    if (!token || sending) return;
    const text = (overrideText !== undefined ? overrideText : inputText).trim();
    if (!text && !selectedFile) return;

    setSending(true);
    setChatError(null);
    const fileToSend = selectedFile;
    if (overrideText === undefined) setInputText("");
    setSelectedFile(null);

    try {
      const res = fileToSend
        ? await api.uploadResume(token, fileToSend, text, activeConvId)
        : await api.sendChat(token, text, activeConvId);

      setActiveConvId(res.conversation_id);
      setMessages((prev) => {
        if (activeConvId === res.conversation_id) {
          return [...prev, res.user_message, res.assistant_message];
        }
        return [res.user_message, res.assistant_message];
      });

      const list = await loadConversations(token, searchQuery);
      const updated = list.find((c) => c.id === res.conversation_id) || null;
      setActiveConv(updated);
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "Something went wrong. Please retry.");
      if (fileToSend) setSelectedFile(fileToSend);
    } finally {
      setSending(false);
    }
  };

  const handleFeedback = async (messageId: string, sentiment: SentimentType) => {
    if (!token) return;
    try {
      await api.submitFeedback(token, messageId, sentiment);
      setMessages((prev) =>
        prev.map((m) => (m.id === messageId ? { ...m, human_sentiment: sentiment } : m))
      );
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "Could not save feedback.");
    }
  };

  const sessionTokens = messages.reduce(
    (sum, m) => sum + (m.telemetry?.total_tokens || 0),
    0
  );
  const sessionCostUsd = messages.reduce(
    (sum, m) => sum + (m.telemetry?.cost_usd || 0),
    0
  );
  const sessionCostInr = messages.reduce(
    (sum, m) => sum + (m.telemetry?.cost_inr || 0),
    0
  );

  if (!authReady) {
    return (
      <div className="min-h-[100dvh] flex items-center justify-center bg-wa-panel text-sm text-wa-muted">
        Loading Alumnx AI Labs Assistant...
      </div>
    );
  }

  if (!token || !user) {
    return <LoginModal onLogin={handleLogin} loading={loginLoading} error={loginError} />;
  }

  return (
    <div className="h-[100dvh] w-full flex overflow-hidden bg-wa-panel">
      {/* Mobile backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/30 z-20 md:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Left Sidebar — Persistent Conversations */}
      <aside
        className={`fixed md:static inset-y-0 left-0 z-30 w-[310px] lg:w-[340px] shrink-0 bg-white border-r border-wa-border flex flex-col transition-transform duration-200 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full md:translate-x-0"
        }`}
      >
        {/* Sidebar header */}
        <div className="h-16 px-4 bg-wa-panel border-b border-wa-divider flex items-center justify-between gap-2 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 rounded-full bg-wa-teal text-white flex items-center justify-center font-semibold text-sm shrink-0">
              {user.name.slice(0, 1).toUpperCase()}
            </div>
            <div className="min-w-0">
              <p className="text-sm font-semibold text-wa-ink truncate">{user.name}</p>
              <p className="text-[11px] text-wa-subtle truncate">{user.email}</p>
            </div>
          </div>
          <div className="flex items-center gap-1 shrink-0">
            <button
              type="button"
              onClick={handleNewChat}
              title="New chat"
              className="p-2 rounded-full text-wa-muted hover:bg-wa-divider hover:text-wa-teal transition-colors"
            >
              <MessageSquarePlus className="w-5 h-5" />
            </button>
            <button
              type="button"
              onClick={handleLogout}
              title="Sign out"
              className="p-2 rounded-full text-wa-muted hover:bg-wa-divider hover:text-red-600 transition-colors"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Search */}
        <div className="p-2.5 border-b border-wa-divider bg-white shrink-0">
          <div className="relative">
            <Search className="w-4 h-4 text-wa-subtle absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search conversations"
              className="w-full rounded-lg bg-wa-panel pl-9 pr-3 py-2 text-xs text-wa-ink placeholder:text-wa-subtle focus:outline-none focus:ring-2 focus:ring-wa-teal/20"
            />
          </div>
        </div>

        {/* Conversation list */}
        <div className="flex-1 overflow-y-auto wa-scrollbar divide-y divide-wa-divider/70">
          {conversations.length === 0 ? (
            <div className="p-6 text-center text-xs text-wa-subtle">
              No conversations yet. Ask a question or upload a resume to start.
            </div>
          ) : (
            conversations.map((conv) => {
              const isActive = conv.id === activeConvId;
              return (
                <div
                  key={conv.id}
                  onClick={() => {
                    if (token) loadConversationMessages(token, conv.id);
                    setSidebarOpen(false);
                  }}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && token) {
                      loadConversationMessages(token, conv.id);
                      setSidebarOpen(false);
                    }
                  }}
                  className={`group px-3.5 py-3 cursor-pointer flex items-start gap-2.5 transition-colors ${
                    isActive ? "bg-wa-panel border-l-[3px] border-l-wa-teal" : "hover:bg-wa-panel/50"
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-[13px] font-medium text-wa-ink truncate">{conv.title}</p>
                      <span className="text-[10px] text-wa-subtle shrink-0">
                        {formatDateShort(conv.updated_at)}
                      </span>
                    </div>
                    <p className="text-xs text-wa-muted truncate mt-0.5">
                      {conv.last_message_preview || "Empty chat"}
                    </p>
                    <div className="flex items-center justify-between mt-1.5">
                      <span className="text-[10px] font-mono tabular-nums text-wa-subtle">
                        {formatTokens(conv.total_tokens)} tok · {formatInr(conv.total_cost_inr)}
                      </span>
                      <button
                        type="button"
                        onClick={(e) => handleDeleteConversation(e, conv.id)}
                        title="Delete conversation"
                        className="opacity-0 group-hover:opacity-100 p-1 rounded text-wa-subtle hover:text-red-600 transition-opacity"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Bottom Dashboard link */}
        <div className="p-3 border-t border-wa-divider bg-wa-panel/60 shrink-0">
          <Link
            href="/dashboard"
            className="w-full flex items-center justify-center gap-2 rounded-lg bg-white border border-wa-border hover:border-wa-teal hover:text-wa-teal text-wa-ink py-2 px-3 text-xs font-medium transition-colors"
          >
            <BarChart3 className="w-4 h-4 text-wa-teal" />
            Analytics Dashboard
          </Link>
        </div>
      </aside>

      {/* Main Chat Pane */}
      <main className="flex-1 flex flex-col min-w-0 h-full">
        {/* Chat Header */}
        <header className="h-16 px-4 bg-wa-panel border-b border-wa-border flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="md:hidden p-1.5 rounded-lg text-wa-muted hover:bg-wa-divider"
              aria-label="Open chat history"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="w-9 h-9 rounded-full bg-wa-teal text-white flex items-center justify-center font-bold text-xs shrink-0">
              AX
            </div>
            <div className="min-w-0">
              <h1 className="text-sm font-semibold text-wa-ink truncate">
                {activeConv ? activeConv.title : "Alumnx AI Labs Assistant"}
              </h1>
              <p className="text-[11px] text-wa-teal flex items-center gap-1 truncate">
                <span className="inline-block w-1.5 h-1.5 rounded-full bg-wa-teal" />
                gemini-3.1-flash-lite · Grounded KB + MCP Jobs
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <div
              title={`Session total: ${formatUsd(sessionCostUsd)}`}
              className="hidden sm:inline-flex items-center gap-1.5 rounded-full bg-white border border-wa-divider px-3 py-1 text-[11px] font-mono tabular-nums text-wa-muted"
            >
              <Cpu className="w-3.5 h-3.5 text-wa-teal" />
              <span>{formatTokens(sessionTokens)} tok</span>
              <span>·</span>
              <span className="text-wa-ink font-medium">{formatInr(sessionCostInr)}</span>
            </div>
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 rounded-lg bg-white border border-wa-border hover:border-wa-teal px-2.5 py-1.5 text-xs font-medium text-wa-ink transition-colors"
            >
              <BarChart3 className="w-3.5 h-3.5 text-wa-teal" />
              <span className="hidden lg:inline">Dashboard</span>
            </Link>
          </div>
        </header>

        {/* Message Stream */}
        <div className="flex-1 overflow-y-auto wa-wallpaper wa-scrollbar px-3 sm:px-6 lg:px-10 py-5">
          <div className="max-w-4xl mx-auto space-y-3.5">
            {loadingMessages ? (
              <div className="text-center text-xs text-wa-muted py-12">Loading conversation...</div>
            ) : messages.length === 0 ? (
              <div className="py-10 flex flex-col items-center text-center">
                <div className="w-12 h-12 rounded-full bg-wa-teal/10 border border-wa-teal/20 flex items-center justify-center text-wa-teal mb-3">
                  <Sparkles className="w-6 h-6" />
                </div>
                <h2 className="text-base font-semibold text-wa-ink">
                  Ask anything about Alumnx AI Labs
                </h2>
                <p className="text-xs text-wa-muted mt-1 max-w-md leading-relaxed">
                  Get strictly grounded answers with section citations, search live Alumnx jobs, or upload a PDF/DOCX resume for in-memory PII-redacted matching.
                </p>

                <div className="mt-5 inline-flex items-center gap-1.5 rounded-full bg-white/90 border border-wa-divider px-3 py-1 text-[11px] text-wa-muted shadow-sm">
                  <ShieldCheck className="w-3.5 h-3.5 text-wa-teal" />
                  Zero hallucination gate · Zero resumes saved to disk · post_job blocked
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 mt-6 w-full max-w-xl">
                  {STARTER_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => handleSend(prompt)}
                      className="text-left rounded-lg bg-white hover:bg-wa-teal-soft/70 border border-wa-divider hover:border-wa-teal/40 px-3.5 py-2.5 text-xs text-wa-ink shadow-[0_1px_1px_rgba(17,27,33,0.04)] transition-colors"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg) => (
                <MessageBubble
                  key={msg.id}
                  message={msg}
                  onFeedback={handleFeedback}
                  onSelectCitation={setActiveCitation}
                />
              ))
            )}

            {sending && (
              <div className="flex justify-start">
                <div className="rounded-lg rounded-tl-none bg-white px-4 py-3 shadow-[0_1px_1px_rgba(17,27,33,0.08)] flex items-center gap-1.5">
                  <span className="typing-dot w-2 h-2 rounded-full bg-wa-teal/70" />
                  <span className="typing-dot w-2 h-2 rounded-full bg-wa-teal/70" />
                  <span className="typing-dot w-2 h-2 rounded-full bg-wa-teal/70" />
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Error banner */}
        {chatError && (
          <div className="px-4 py-2 bg-red-50 border-t border-red-200 flex items-center justify-between gap-2 text-xs text-red-700 shrink-0">
            <span>{chatError}</span>
            <button type="button" onClick={() => setChatError(null)}>
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Selected Resume Preview Chip */}
        {selectedFile && (
          <div className="px-4 py-2 bg-emerald-50 border-t border-emerald-200 flex items-center justify-between gap-2 shrink-0">
            <div className="flex items-center gap-2 min-w-0">
              <FileText className="w-4 h-4 text-wa-teal shrink-0" />
              <span className="text-xs font-medium text-wa-ink truncate">{selectedFile.name}</span>
              <span className="text-[10px] text-emerald-800 bg-white border border-emerald-200 px-1.5 py-0.5 rounded-full shrink-0">
                PII redacted in-memory
              </span>
            </div>
            <button
              type="button"
              onClick={() => setSelectedFile(null)}
              className="text-wa-subtle hover:text-wa-ink"
              aria-label="Remove attached resume"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Input Composer */}
        <footer className="px-3 sm:px-5 py-3 bg-wa-panel border-t border-wa-border shrink-0">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="max-w-4xl mx-auto flex items-center gap-2"
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.docx"
              onChange={handleFileChange}
              className="hidden"
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={sending}
              title="Upload PDF or DOCX resume (max 5 MB, processed in-memory)"
              className="p-2.5 rounded-full text-wa-muted hover:bg-wa-divider hover:text-wa-teal disabled:opacity-50 transition-colors shrink-0"
            >
              <Paperclip className="w-5 h-5" />
            </button>

            <input
              type="text"
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              placeholder={
                selectedFile
                  ? "Optional note (e.g. Looking for remote AI Engineer roles)"
                  : "Ask about Alumnx programs, cohorts, jobs, or attach a resume..."
              }
              disabled={sending}
              className="flex-1 rounded-full bg-white border border-wa-divider px-4 py-2.5 text-sm text-wa-ink placeholder:text-wa-subtle focus:outline-none focus:border-wa-teal focus:ring-2 focus:ring-wa-teal/15"
            />

            <button
              type="submit"
              disabled={sending || (!inputText.trim() && !selectedFile)}
              aria-label="Send message"
              className="p-2.5 rounded-full bg-wa-teal hover:bg-wa-teal-dark disabled:opacity-40 text-white transition-colors shrink-0"
            >
              <Send className="w-4 h-4" />
            </button>
          </form>
        </footer>
      </main>

      {/* Citation Source Preview Modal */}
      {activeCitation && (
        <div
          className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4"
          onClick={() => setActiveCitation(null)}
        >
          <div
            className="bg-white rounded-xl border border-wa-divider shadow-lg max-w-lg w-full p-5"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-[11px] font-medium text-wa-teal inline-flex items-center gap-1">
                  <BookOpen className="w-3.5 h-3.5" />
                  Knowledge Base Citation
                </p>
                <h3 className="text-base font-semibold text-wa-ink mt-1">
                  {activeCitation.section}
                </h3>
                <p className="text-xs font-mono text-wa-subtle mt-0.5">
                  Page {activeCitation.pages} · Relevance {(activeCitation.relevance_score * 100).toFixed(0)}%
                </p>
              </div>
              <button
                type="button"
                onClick={() => setActiveCitation(null)}
                className="p-1 rounded-lg text-wa-subtle hover:bg-wa-panel hover:text-wa-ink"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="mt-4 rounded-lg bg-wa-panel p-3.5 text-sm text-wa-ink leading-relaxed border border-wa-divider">
              &ldquo;{activeCitation.snippet}&rdquo;
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
