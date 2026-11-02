import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Check,
  ChevronRight,
  CircleHelp,
  Clock3,
  FileText,
  Layers3,
  LoaderCircle,
  MessageSquare,
  Plus,
  Radio,
  Search,
  Ticket,
  Trash2,
  Upload,
  X,
} from "lucide-react";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

type Base = {
  id: string;
  name: string;
  versions: string[];
  latest_version: string;
};

function Markdown({ children }: { children: string }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      skipHtml
      components={{
        a: ({ children, ...props }) => (
          <a {...props} target="_blank" rel="noopener noreferrer">
            {children}
          </a>
        ),
      }}
    >
      {children}
    </ReactMarkdown>
  );
}

type View = "Ask" | "Knowledge" | "Tickets" | "Activity";
type Doc = {
  base_id: string;
  base_name: string;
  id: string;
  title: string;
  version: string;
  chunks: number;
  created_at: string;
};
type Evidence = {
  citation: string;
  title: string;
  content: string;
  document_id: string;
  version: string;
  source: string;
};
type Run = {
  base_id?: string;
  version?: string;
  id: string;
  question: string;
  answer: string;
  evidence: Evidence[];
  trace: Stage[];
  mode: string;
  elapsed_ms: number;
};
type Stage = { stage: string; detail: string };
type SupportTicket = {
  id: string;
  title: string;
  description: string;
  status: string;
  created_at: string;
  run_id: string | null;
};

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch("/api" + path, {
    ...options,
    headers: { "Content-Type": "application/json", ...options?.headers },
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(
      typeof payload?.detail === "string"
        ? payload.detail
        : `Request failed (${response.status}).`,
    );
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

function Modal({
  title,
  children,
  close,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
}) {
  return (
    <div className="overlay" onClick={close}>
      <section
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
      >
        <header>
          <h2>{title}</h2>
          <button className="icon" onClick={close} aria-label="Close">
            <X size={20} />
          </button>
        </header>
        {children}
      </section>
    </div>
  );
}

export default function App() {
  const [view, setView] = useState<View>("Ask");
  const [docs, setDocs] = useState<Doc[]>([]);
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [history, setHistory] = useState<Run[]>([]);
  const [question, setQuestion] = useState("");
  const [version, setVersion] = useState("latest");
  const [baseId, setBaseId] = useState("");
  const [bases, setBases] = useState<Base[]>([]);
  const [newBaseName, setNewBaseName] = useState("");
  const [run, setRun] = useState<Run | null>(null);
  const [stages, setStages] = useState<Stage[]>([]);
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [online, setOnline] = useState(false);
  const [modelReady, setModelReady] = useState(false);
  const [addDoc, setAddDoc] = useState(false);
  const [ticketDraft, setTicketDraft] = useState(false);
  const [source, setSource] = useState<{
    title: string;
    content: string;
    version: string;
  } | null>(null);
  const [documentForm, setDocumentForm] = useState({
    title: "",
    version: "",
    base_id: "",
    content: "",
    source: "",
  });
  const [ticketForm, setTicketForm] = useState({ title: "", description: "" });
  const [filter, setFilter] = useState("");

  async function refresh() {
    const [knowledge, items, runs, health, baseList] = await Promise.all([
      api<Doc[]>("/documents"),
      api<SupportTicket[]>("/tickets"),
      api<{ result: Run | null }[]>("/runs"),
      api<{ model_configured: boolean }>("/health"),
      api<Base[]>("/bases"),
    ]);
    setDocs(knowledge);
    setBases(baseList);
    setBaseId((current) =>
      baseList.some((b) => b.id === current)
        ? current
        : (baseList[0]?.id ?? ""),
    );
    setTickets(items);
    setHistory(runs.flatMap((r) => (r.result ? [r.result] : [])));
    setOnline(true);
    setModelReady(health.model_configured);
  }
  useEffect(() => {
    refresh().catch(() => {
      setOnline(false);
      setError(
        "Cannot reach the workspace. Start the local API and try again.",
      );
    });
  }, []);
  useEffect(() => {
    if (notice) {
      const timer = setTimeout(() => setNotice(""), 4000);
      return () => clearTimeout(timer);
    }
  }, [notice]);

  async function ask(event?: FormEvent, suggestion?: string) {
    event?.preventDefault();
    const text = (suggestion ?? question).trim();
    if (text.length < 3 || busy || !baseId) return;
    setQuestion(text);
    setBusy(true);
    setRun(null);
    setStages([]);
    setError("");
    try {
      const response = await fetch("/api/ask/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: text, version, base_id: baseId }),
      });
      if (!response.ok || !response.body)
        throw new Error(
          "The request could not be completed. Please try again.",
        );
      const reader = response.body.getReader(),
        decoder = new TextDecoder();
      let buffer = "",
        completed = false;
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let boundary: number;
        while ((boundary = buffer.indexOf("\n\n")) !== -1) {
          const block = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          const kind = block
            .split("\n")
            .find((l) => l.startsWith("event: "))
            ?.slice(7);
          const raw = block
            .split("\n")
            .find((l) => l.startsWith("data: "))
            ?.slice(6);
          if (!raw) continue;
          const data = JSON.parse(raw);
          if (kind === "stage") setStages((previous) => [...previous, data]);
          if (kind === "result") {
            setRun(data);
            completed = true;
          }
        }
      }
      if (!completed)
        throw new Error(
          "The connection ended before the answer was complete. Please retry.",
        );
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function saveDocument(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      await api("/documents", {
        method: "POST",
        body: JSON.stringify(documentForm),
      });
      await refresh();
      setAddDoc(false);
      selectBase(documentForm.base_id);
      setDocumentForm({
        title: "",
        version: "",
        base_id: "",
        content: "",
        source: "",
      });
      setNotice("Document added to your knowledge base.");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }
  async function saveTicket(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      await api("/tickets", {
        method: "POST",
        body: JSON.stringify({ ...ticketForm, run_id: run?.id ?? null }),
      });
      await refresh();
      setTicketDraft(false);
      setNotice("Ticket created. Your investigation is attached.");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }
  async function openSource(id: string) {
    try {
      setSource(await api(`/documents/${id}`));
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function removeDocument(doc: Doc) {
    if (!window.confirm(`Delete “${doc.title}” from the knowledge base?`))
      return;
    try {
      await api(`/documents/${doc.id}`, { method: "DELETE" });
      await refresh();
      setNotice("Document removed from search.");
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const selectedBase = bases.find((b) => b.id === baseId);
  const scopedDocs = docs.filter((d) => d.base_id === baseId);
  const versions = selectedBase?.versions ?? [];
  function selectBase(id: string) {
    setBaseId(id);
    setVersion("latest");
    setRun(null);
    setStages([]);
  }
  async function createBase() {
    if (!newBaseName.trim()) return;
    try {
      const created = await api<Base>("/bases", {
        method: "POST",
        body: JSON.stringify({ name: newBaseName.trim() }),
      });
      await refresh();
      setDocumentForm((f) => ({ ...f, base_id: created.id, version: "" }));
      setNewBaseName("");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  const baseOptions = bases.map((b) => (
    <option key={b.id} value={b.id}>
      {b.name}
    </option>
  ));

  const nav: [View, typeof MessageSquare][] = [
    ["Ask", MessageSquare],
    ["Knowledge", BookOpen],
    ["Tickets", Ticket],
    ["Activity", Radio],
  ];
  const suggestions = [
    "How do I troubleshoot a Redis connection timeout?",
    "How do version-specific questions work?",
    "How do I escalate an unresolved question?",
  ];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="/" aria-label="TraceRT home">
          <img src="/favicon.svg" alt="" />
          <span>
            Trace<span className="brand-rt">RT</span>
          </span>
        </a>
        <div className="workspace">
          <div className="avatar">R</div>
          <div>
            <strong>Roundtable</strong>
            <small>Personal workspace</small>
          </div>
          <ChevronRight size={15} />
        </div>
        <div className="nav-label">WORKSPACE</div>
        <nav>
          {nav.map(([name, Icon]) => (
            <button
              key={name}
              className={view === name ? "active" : ""}
              onClick={() => {
                setView(name);
                setFilter("");
              }}
            >
              <Icon size={18} />
              <span>{name}</span>
              {name === "Tickets" &&
                tickets.filter((t) => t.status !== "resolved").length > 0 && (
                  <b>{tickets.filter((t) => t.status !== "resolved").length}</b>
                )}
            </button>
          ))}
        </nav>
        <div className="sidebar-note">
          <div className="mini-logo">
            <Layers3 size={18} />
          </div>
          <strong>Good answers leave a trail.</strong>
          <p>
            Connect knowledge. Follow the evidence. Keep your team in the loop.
          </p>
        </div>
        <div className="profile">
          <div className="avatar neutral">TC</div>
          <div>
            <strong>Tianchen's workspace</strong>
            <small>Local development</small>
          </div>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div>
            <span className="muted">Workspace</span>
            <ChevronRight size={13} />
            <strong>{view}</strong>
          </div>
          <span className="connection">
            <i className={online ? "live" : ""} />
            {online ? "Connected" : "Offline"}
          </span>
        </header>
        <main>
          {error && (
            <div className="alert" role="alert">
              <CircleHelp size={18} />
              <span>{error}</span>
              <button
                className="icon"
                aria-label="Dismiss error"
                onClick={() => setError("")}
              >
                <X size={16} />
              </button>
            </div>
          )}
          {notice && (
            <div className="toast" role="status">
              <Check size={17} />
              {notice}
            </div>
          )}
          {view === "Ask" && (
            <>
              <div className="page-kicker">
                <span className="live-dot" /> THE SUPPORT ROUNDTABLE
              </div>
              <div className="ask-heading">
                <h1>A clearer path to the answer</h1>
              </div>
              <form className="composer" onSubmit={ask}>
                <textarea
                  aria-label="Your support question"
                  placeholder="Describe the issue, paste an error, or ask a question…"
                  value={question}
                  maxLength={4000}
                  onChange={(e) => setQuestion(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
                      e.preventDefault();
                      ask();
                    }
                  }}
                />
                <div className="composer-bottom">
                  <span className="scope">
                    <BookOpen size={15} />
                    <label>
                      Base{" "}
                      <select
                        aria-label="Knowledge base"
                        value={baseId}
                        disabled={busy}
                        onChange={(e) => selectBase(e.target.value)}
                      >
                        {baseOptions}
                      </select>
                    </label>
                    <label>
                      Version{" "}
                      <select
                        aria-label="Document version"
                        value={version}
                        disabled={busy}
                        onChange={(e) => {
                          setVersion(e.target.value);
                          setRun(null);
                          setStages([]);
                        }}
                      >
                        <option value="latest">
                          {selectedBase?.latest_version ?? "1.0"} (newest)
                        </option>
                        <option value="all">All</option>
                        {versions
                          .filter((v) => v !== selectedBase?.latest_version)
                          .map((v) => (
                            <option key={v} value={v}>
                              {v}
                            </option>
                          ))}
                      </select>
                    </label>
                    <small>
                      {
                        scopedDocs.filter(
                          (d) =>
                            version === "all" ||
                            d.version ===
                              (version === "latest"
                                ? selectedBase?.latest_version
                                : version),
                        ).length
                      }{" "}
                      documents
                    </small>
                  </span>
                  <button
                    className="primary"
                    disabled={busy || !baseId || question.trim().length < 3}
                  >
                    {busy ? (
                      <LoaderCircle className="spin" size={17} />
                    ) : (
                      <ArrowRight size={18} />
                    )}
                    <span>{busy ? "Investigating" : "Ask TraceRT"}</span>
                  </button>
                </div>
              </form>
              {!run && !busy && (
                <div className="suggestions">
                  {suggestions.map((s, i) => (
                    <button key={s} onClick={() => ask(undefined, s)}>
                      <span className="suggestion-number">0{i + 1}</span>
                      <span>{s}</span>
                      <ArrowUpRight size={16} />
                    </button>
                  ))}
                </div>
              )}
              {(busy || run) && (
                <div className="result-layout">
                  <section className="answer-panel">
                    <div className="section-heading">
                      <div className="label">
                        <MessageSquare size={17} />{" "}
                        {busy ? "Working on your question" : "Response"}
                      </div>
                      {run && (
                        <span className="badge">
                          {run.mode === "model"
                            ? "AI-assisted"
                            : run.mode === "insufficient_evidence"
                              ? "More context needed"
                              : "Source excerpts"}
                        </span>
                      )}
                    </div>
                    {run ? (
                      <>
                        <div className="answer-text markdown">
                          <Markdown>{run.answer}</Markdown>
                        </div>
                        <div className="answer-actions">
                          <small>
                            <Clock3 size={13} />
                            {run.elapsed_ms.toLocaleString()} ms
                          </small>
                          <button
                            className="secondary"
                            onClick={() => {
                              setTicketForm({
                                title: run.question.slice(0, 160),
                                description: run.answer,
                              });
                              setTicketDraft(true);
                            }}
                          >
                            <Plus size={15} />
                            Create ticket
                          </button>
                        </div>
                      </>
                    ) : (
                      <div className="working">
                        <LoaderCircle className="spin" size={22} />
                        <p>Following the evidence…</p>
                      </div>
                    )}
                  </section>
                  <aside className="trace-panel">
                    <div className="label">
                      <Radio size={16} />
                      Execution trail
                    </div>
                    {(run?.trace ?? stages).map((s, i) => (
                      <div className="stage" key={i}>
                        <span>
                          <Check size={12} />
                        </span>
                        <div>
                          <strong>{s.stage}</strong>
                          <p>{s.detail}</p>
                        </div>
                      </div>
                    ))}
                    {run && (
                      <div className="trail-end">Run {run.id.slice(0, 8)}</div>
                    )}
                  </aside>
                </div>
              )}
              {run && run.evidence.length > 0 && (
                <section className="sources">
                  <div className="section-heading">
                    <h3>Sources behind the answer</h3>
                    <span className="muted">
                      {run.evidence.length} passages
                    </span>
                  </div>
                  <div className="source-grid">
                    {run.evidence.map((e) => (
                      <button
                        className="source-card"
                        key={e.citation}
                        onClick={() => openSource(e.document_id)}
                      >
                        <div>
                          <span className="citation">{e.citation}</span>
                          <small>v{e.version}</small>
                          <ArrowUpRight size={15} />
                        </div>
                        <strong>{e.title}</strong>
                        <p>{e.content.slice(0, 135)}…</p>
                      </button>
                    ))}
                  </div>
                </section>
              )}
              {!run && !busy && (
                <div className="ask-foot">
                  <span>
                    <Check size={14} /> Answers grounded in your knowledge
                  </span>
                  <span>
                    <Radio size={14} /> Every step, traceable
                  </span>
                </div>
              )}
            </>
          )}
          {view === "Knowledge" && (
            <>
              <div className="page-header">
                <div>
                  <div className="page-kicker">YOUR SOURCE OF TRUTH</div>
                  <h1>Knowledge</h1>
                  <p>Give every answer a reliable starting point.</p>
                </div>
                <button
                  className="primary"
                  onClick={() => {
                    setDocumentForm((f) => ({
                      ...f,
                      base_id: baseId,
                      version: "",
                    }));
                    setAddDoc(true);
                  }}
                >
                  <Plus size={17} />
                  Add document
                </button>
              </div>
              <div className="metrics">
                <div>
                  <BookOpen size={20} />
                  <strong>{scopedDocs.length}</strong>
                  <span>Documents</span>
                </div>
                <div>
                  <Layers3 size={20} />
                  <strong>
                    {scopedDocs.reduce((n, d) => n + d.chunks, 0)}
                  </strong>
                  <span>Indexed passages</span>
                </div>
                <div>
                  <Check size={20} />
                  <strong>{versions.length}</strong>
                  <span>Versions</span>
                </div>
              </div>
              <div className="table-panel">
                <div className="table-toolbar">
                  <label className="base-filter">
                    Base{" "}
                    <select
                      aria-label="Knowledge list base"
                      value={baseId}
                      onChange={(e) => selectBase(e.target.value)}
                    >
                      {baseOptions}
                    </select>
                  </label>
                  <label className="search">
                    <Search size={15} />
                    <input
                      aria-label="Search documents"
                      placeholder="Find a document…"
                      value={filter}
                      onChange={(e) => setFilter(e.target.value)}
                    />
                  </label>
                </div>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>DOCUMENT</th>
                        <th>BASE</th>
                        <th>VERSION</th>
                        <th>PASSAGES</th>
                        <th>ADDED</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {scopedDocs
                        .filter((d) =>
                          d.title.toLowerCase().includes(filter.toLowerCase()),
                        )
                        .map((d) => (
                          <tr key={d.id}>
                            <td>
                              <button
                                className="document-link"
                                onClick={() => openSource(d.id)}
                              >
                                <FileText size={19} />
                                {d.title}
                              </button>
                            </td>
                            <td>
                              <span className="badge base-badge">
                                {d.base_name}
                              </span>
                            </td>
                            <td>
                              <span className="badge">{d.version}</span>
                            </td>
                            <td>{d.chunks}</td>
                            <td>
                              {new Date(d.created_at).toLocaleDateString()}
                            </td>
                            <td>
                              <button
                                className="icon danger"
                                aria-label={`Delete ${d.title}`}
                                onClick={() => removeDocument(d)}
                              >
                                <Trash2 size={16} />
                              </button>
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
                {!scopedDocs.length && (
                  <div className="empty">
                    Add your first document to start building your knowledge
                    base.
                  </div>
                )}
              </div>
            </>
          )}
          {view === "Tickets" && (
            <>
              <div className="page-header">
                <div>
                  <div className="page-kicker">
                    KEEP THE CONVERSATION MOVING
                  </div>
                  <h1>Team inbox</h1>
                  <p>Turn an investigation into the next clear action.</p>
                </div>
                <span className="count-label">{tickets.length} tickets</span>
              </div>
              <div className="ticket-columns">
                {(["open", "in_progress", "resolved"] as const).map(
                  (status) => (
                    <section className="ticket-column" key={status}>
                      <header>
                        <span className={`status-dot ${status}`} />
                        <h3>{status.replace("_", " ")}</h3>
                        <span>
                          {tickets.filter((t) => t.status === status).length}
                        </span>
                      </header>
                      {tickets
                        .filter((t) => t.status === status)
                        .map((t) => (
                          <article className="ticket-card" key={t.id}>
                            <small>RT–{t.id.slice(0, 6).toUpperCase()}</small>
                            <h3>{t.title}</h3>
                            <p>{t.description.slice(0, 150)}…</p>
                            <footer>
                              <span>
                                {new Date(t.created_at).toLocaleDateString()}
                              </span>
                              <select
                                aria-label={`Status for ${t.title}`}
                                value={t.status}
                                onChange={async (e) => {
                                  try {
                                    await api(`/tickets/${t.id}`, {
                                      method: "PATCH",
                                      body: JSON.stringify({
                                        status: e.target.value,
                                      }),
                                    });
                                    await refresh();
                                  } catch (error) {
                                    setError((error as Error).message);
                                  }
                                }}
                              >
                                {["open", "in_progress", "resolved"].map(
                                  (s) => (
                                    <option key={s} value={s}>
                                      {s.replace("_", " ")}
                                    </option>
                                  ),
                                )}
                              </select>
                            </footer>
                          </article>
                        ))}
                      {!tickets.some((t) => t.status === status) && (
                        <div className="column-empty">Nothing here yet.</div>
                      )}
                    </section>
                  ),
                )}
              </div>
            </>
          )}
          {view === "Activity" && (
            <>
              <div className="page-header">
                <div>
                  <div className="page-kicker">A RECORD OF THE REASONING</div>
                  <h1>Activity</h1>
                  <p>Revisit answers, evidence, and the path between them.</p>
                </div>
                <span className="count-label">
                  {history.length} recent runs
                </span>
              </div>
              <div className="activity-list">
                {history.map((r) => (
                  <button
                    key={r.id}
                    onClick={() => {
                      if (r.base_id && bases.some((b) => b.id === r.base_id))
                        setBaseId(r.base_id);
                      setVersion(r.version ?? "all");
                      setRun(r);
                      setQuestion(r.question);
                      setView("Ask");
                    }}
                  >
                    <div className="activity-symbol">
                      <Radio size={18} />
                    </div>
                    <div>
                      <strong>{r.question}</strong>
                      <small>
                        {r.id.slice(0, 8)} · {r.evidence.length} evidence
                        passages ·{" "}
                        {r.mode === "model"
                          ? "AI-assisted"
                          : "Evidence retrieval"}
                      </small>
                    </div>
                    <span>{r.elapsed_ms.toLocaleString()} ms</span>
                    <ChevronRight size={17} />
                  </button>
                ))}
                {!history.length && (
                  <div className="empty">
                    Your first investigation will appear here.
                  </div>
                )}
              </div>
            </>
          )}
        </main>
        <footer className="page-footer">
          <span>
            TraceRT <span className="muted">/ Roundtable</span>
          </span>
          <span>
            {modelReady ? "AI-assisted answers" : "Evidence-first workspace"}
            <span className="footer-dot">·</span>v0.1
          </span>
        </footer>
      </div>
      {addDoc && (
        <Modal title="Add to your knowledge" close={() => setAddDoc(false)}>
          <form onSubmit={saveDocument}>
            <label>
              Knowledge base
              <select
                aria-label="Upload knowledge base"
                required
                value={documentForm.base_id}
                onChange={(e) => {
                  const value = e.target.value;
                  setDocumentForm((f) => ({
                    ...f,
                    base_id: value,
                    version: "",
                  }));
                }}
              >
                <option value="" disabled>
                  Select a base
                </option>
                {baseOptions}
              </select>
            </label>
            <div className="new-base-row">
              <input
                aria-label="New knowledge base name"
                placeholder="New base name"
                value={newBaseName}
                maxLength={80}
                onChange={(e) => setNewBaseName(e.target.value)}
              />
              <button
                type="button"
                className="secondary"
                disabled={!newBaseName.trim()}
                onClick={createBase}
              >
                Create base
              </button>
            </div>
            <label className="file-upload">
              <Upload size={20} />
              <span>Choose a Markdown or text file</span>
              <input
                type="file"
                accept=".md,.txt,.markdown"
                onChange={async (e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  if (file.size > 200_000) {
                    setError("Choose a file smaller than 200 KB.");
                    return;
                  }
                  const content = await file.text();
                  setDocumentForm((f) => ({
                    ...f,
                    content,
                    title: file.name.replace(/\.[^.]+$/, ""),
                  }));
                }}
              />
            </label>
            <label>
              Title
              <input
                required
                maxLength={160}
                value={documentForm.title}
                onChange={(e) => {
                  const value = e.target.value;
                  setDocumentForm((f) => ({ ...f, title: value }));
                }}
              />
            </label>
            <div className="form-row">
              <label>
                Version <span className="muted">optional</span>
                <input
                  placeholder={`${bases.find((b) => b.id === documentForm.base_id)?.latest_version ?? "1.0"} (newest)`}
                  pattern="[0-9]+(\.[0-9]+)*"
                  maxLength={60}
                  value={documentForm.version}
                  onChange={(e) => {
                    const value = e.target.value;
                    setDocumentForm((f) => ({ ...f, version: value }));
                  }}
                />
              </label>
              <label>
                Source URL <span className="muted">optional</span>
                <input
                  type="url"
                  value={documentForm.source}
                  onChange={(e) => {
                    const value = e.target.value;
                    setDocumentForm((f) => ({ ...f, source: value }));
                  }}
                />
              </label>
            </div>
            <label>
              Content
              <textarea
                required
                rows={9}
                maxLength={200000}
                value={documentForm.content}
                onChange={(e) => {
                  const value = e.target.value;
                  setDocumentForm((f) => ({ ...f, content: value }));
                }}
              />
            </label>
            <div className="modal-actions">
              <button
                type="button"
                className="secondary"
                onClick={() => setAddDoc(false)}
              >
                Cancel
              </button>
              <button className="primary" disabled={saving}>
                {saving ? (
                  <LoaderCircle className="spin" size={16} />
                ) : (
                  <Plus size={16} />
                )}
                Add document
              </button>
            </div>
          </form>
        </Modal>
      )}
      {ticketDraft && (
        <Modal
          title="Create a support ticket"
          close={() => setTicketDraft(false)}
        >
          <form onSubmit={saveTicket}>
            <p className="muted">
              Review the details before sharing them with your team.
            </p>
            <label>
              Summary
              <input
                required
                maxLength={160}
                value={ticketForm.title}
                onChange={(e) => {
                  const value = e.target.value;
                  setTicketForm((f) => ({ ...f, title: value }));
                }}
              />
            </label>
            <label>
              Description
              <textarea
                required
                rows={10}
                maxLength={20000}
                value={ticketForm.description}
                onChange={(e) => {
                  const value = e.target.value;
                  setTicketForm((f) => ({ ...f, description: value }));
                }}
              />
            </label>
            <div className="modal-actions">
              <button
                type="button"
                className="secondary"
                onClick={() => setTicketDraft(false)}
              >
                Cancel
              </button>
              <button className="primary" disabled={saving}>
                <Ticket size={16} />
                Create ticket
              </button>
            </div>
          </form>
        </Modal>
      )}
      {source && (
        <Modal title={source.title} close={() => setSource(null)}>
          <span className="badge">Version {source.version}</span>
          <pre className="source-content">{source.content}</pre>
        </Modal>
      )}
    </div>
  );
}
