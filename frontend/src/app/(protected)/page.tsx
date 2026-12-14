"use client";

import { ChangeEvent, FormEvent, useCallback, useEffect, useState } from "react";
import LineItemsTable from "@/components/LineItemsTable";
import { DocumentRecord, apiFetch, invoiceFields, isProcessing, statusLabel } from "@/lib/api";

function envBytes(value: string | undefined, fallback: number): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

const MAX_UPLOAD_BYTES = envBytes(process.env.NEXT_PUBLIC_MAX_UPLOAD_BYTES, 4 * 1024 * 1024);
const MAX_TOTAL_UPLOAD_BYTES = envBytes(process.env.NEXT_PUBLIC_MAX_TOTAL_UPLOAD_BYTES, MAX_UPLOAD_BYTES);

function formatBytes(bytes: number): string {
  const megabyte = 1024 * 1024;
  if (bytes >= megabyte) {
    const amount = bytes / megabyte;
    return `${Number.isInteger(amount) ? amount.toFixed(0) : amount.toFixed(1)} MB`;
  }
  if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${bytes} B`;
}

function validateSelection(fileList: FileList | null): string {
  if (!fileList?.length) return "";
  const selected = Array.from(fileList);
  const tooLarge = selected.find((file) => file.size > MAX_UPLOAD_BYTES);
  if (tooLarge) {
    return `${tooLarge.name} is ${formatBytes(tooLarge.size)}. The per-file limit is ${formatBytes(MAX_UPLOAD_BYTES)}.`;
  }
  const total = selected.reduce((sum, file) => sum + file.size, 0);
  if (total > MAX_TOTAL_UPLOAD_BYTES) {
    return `Selected files total ${formatBytes(total)}. The limit for one upload is ${formatBytes(MAX_TOTAL_UPLOAD_BYTES)}.`;
  }
  return "";
}

export default function Home() {
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [selected, setSelected] = useState<DocumentRecord | null>(null);
  const [corrections, setCorrections] = useState<Record<string, string>>({});
  const [files, setFiles] = useState<FileList | null>(null);
  const [filesError, setFilesError] = useState("");
  const [keyword, setKeyword] = useState("");
  const [query, setQuery] = useState("");
  const [semanticResults, setSemanticResults] = useState<DocumentRecord[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);

  const loadDocuments = useCallback(async () => {
    try {
      const records = await apiFetch<DocumentRecord[]>("/documents?limit=100");
      setDocuments(records);
      setApiOnline(true);
    } catch {
      setApiOnline(false);
      setMessage((current) => current || "Cannot reach the API. Start the FastAPI server and refresh.");
    }
  }, []);

  const loadDocument = useCallback(async (id: string) => {
    if (!id) return;
    try {
      const document = await apiFetch<DocumentRecord>(`/documents/${id}`);
      setSelected(document);
      setApiOnline(true);
      setCorrections(Object.fromEntries(invoiceFields.map((field) => [field, String(document.invoice?.[field]?.value ?? "")])));
    } catch {
      setApiOnline(false);
    }
  }, []);

  useEffect(() => {
    void loadDocuments();
    const interval = window.setInterval(() => void loadDocuments(), 3000);
    return () => window.clearInterval(interval);
  }, [loadDocuments]);

  useEffect(() => {
    if (selectedId) void loadDocument(selectedId);
  }, [selectedId, loadDocument]);

  useEffect(() => {
    if (!selectedId || !selected) return;
    const listed = documents.find((document) => document.id === selectedId);
    if (listed && listed.status !== selected.status) {
      void loadDocument(selectedId);
    }
  }, [documents, selectedId, selected, loadDocument]);

  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("document");
    if (id) setSelectedId(id);
  }, []);

  async function upload(event: FormEvent) {
    event.preventDefault();
    if (!files?.length) return;
    const selectionError = validateSelection(files);
    if (selectionError) {
      setFilesError(selectionError);
      setMessage(selectionError);
      return;
    }
    setBusy(true);
    setMessage("");
    setFilesError("");
    const form = new FormData();
    Array.from(files).forEach((file) => form.append("files", file));
    try {
      const accepted = await apiFetch<{ id: string }[]>("/documents", { method: "POST", body: form });
      setMessage(`${accepted.length} document(s) queued for processing.`);
      setFiles(null);
      await loadDocuments();
      if (accepted[0]?.id) setSelectedId(accepted[0].id);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  async function saveCorrections() {
    if (!selected) return;
    setBusy(true);
    try {
      const values: Record<string, string | number | null> = {};
      for (const field of invoiceFields) {
        const value = corrections[field]?.trim() ?? "";
        values[field] = ["subtotal", "tax", "total"].includes(field) && value ? Number(value) : value || null;
      }
      const updated = await apiFetch<DocumentRecord>(`/documents/${selected.id}/fields`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fields: values, corrected_by: "reviewer" }),
      });
      setSelected(updated);
      setMessage("Corrections saved and validations refreshed.");
      await loadDocuments();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Correction failed");
    } finally {
      setBusy(false);
    }
  }

  async function search(event: FormEvent, semantic: boolean) {
    event.preventDefault();
    const term = semantic ? query : keyword;
    try {
      const results = semantic
        ? await apiFetch<DocumentRecord[]>("/search/semantic", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ query: term, limit: 20 }) })
        : await apiFetch<DocumentRecord[]>(`/documents?keyword=${encodeURIComponent(term)}&limit=100`);
      if (semantic) setSemanticResults(results);
      else setDocuments(results);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Search failed");
    }
  }

  async function reprocess() {
    if (!selected) return;
    try {
      await apiFetch<{ id: string; status: string }>(`/documents/${selected.id}/reprocess`, { method: "POST" });
      setMessage("Reprocessing queued.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Reprocessing failed.");
    }
    await loadDocuments();
    await loadDocument(selected.id);
  }

  function chooseFiles(event: ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files;
    const selectionError = validateSelection(selected);
    if (selectionError) {
      event.target.value = "";
      setFiles(null);
      setFilesError(selectionError);
      setMessage(selectionError);
      return;
    }
    setFiles(selected);
    setFilesError("");
  }

  const processingCount = documents.filter((document) => isProcessing(document.status)).length;
  const selectableDocuments = documents;
  const selectedFiles = files ? Array.from(files) : [];
  const selectedBytes = selectedFiles.reduce((sum, file) => sum + file.size, 0);
  const selectedSummary = files?.length ? `${files.length} selected · ${formatBytes(selectedBytes)}` : "No files selected";

  return (
    <main className="shell">
      <header className="topbar">
        <div><p className="eyebrow">DOCUMENT OPERATIONS</p><h1>Invoice workspace</h1></div>
        <div className="topbar-actions">
          {processingCount > 0 && <span className="processing-pill"><span className="spinner" aria-hidden="true" /> {processingCount} processing</span>}
          <span className={`api-badge ${apiOnline === false ? "offline" : ""}`}><i /> {apiOnline === null ? "Checking API…" : apiOnline ? "API connected" : "API unreachable"}</span>
        </div>
      </header>
      {message && <div className="notice" role="status">{message}<button onClick={() => setMessage("")} aria-label="Dismiss">×</button></div>}

      <section className="upload-card card">
        <div><p className="eyebrow">INGEST</p><h2>Upload documents</h2><p className="muted">PDF, images, Excel, and CSV · max {formatBytes(MAX_UPLOAD_BYTES)} per file · {formatBytes(MAX_TOTAL_UPLOAD_BYTES)} per upload</p></div>
        <div className="upload-controls">
          <form onSubmit={upload} className="upload-form">
            <label className="file-picker">Choose files<input type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.tif,.tiff,.xlsx,.xls,.csv" onChange={chooseFiles} /></label>
            <span className="file-name">{selectedSummary}</span>
            <button className="primary" disabled={busy || !files?.length || Boolean(filesError)}>{busy ? <><span className="spinner" aria-hidden="true" /> Working…</> : "Upload & process"}</button>
          </form>
          {filesError && <p className="upload-error" role="alert">{filesError}</p>}
        </div>
      </section>

      <div className="workspace">
        <section className="card list-card">
          <div className="section-heading"><div><p className="eyebrow">WORK QUEUE</p><h2>Documents <span className="count">{selectableDocuments.length}</span></h2></div><button className="icon-button" onClick={() => void loadDocuments()} aria-label="Refresh">↻</button></div>
          <form className="search-row" onSubmit={(event) => void search(event, false)}><input value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="Filter by filename or text" /><button aria-label="Search">⌕</button></form>
          <div className="document-list">
            {selectableDocuments.map((document) => <button key={document.id} className={`document-row ${selectedId === document.id ? "active" : ""}`} onClick={() => setSelectedId(document.id)}>
              <span className="file-icon">▤</span><span className="doc-title"><strong>{document.filename}</strong><small>{document.created_at ? new Date(document.created_at).toLocaleString() : "Recently uploaded"}</small></span><span className={`status status-${document.status}`}>{isProcessing(document.status) && <span className="spinner" aria-hidden="true" />}{statusLabel(document.status)}</span>
            </button>)}
            {!selectableDocuments.length && <p className="empty">No documents yet. Upload one to start.</p>}
          </div>
          <form className="semantic-search" onSubmit={(event) => void search(event, true)}><label htmlFor="semantic-query">Semantic search</label><div className="search-row"><input id="semantic-query" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="e.g. invoices from Acme" /><button>Go</button></div></form>
          {semanticResults.length > 0 && <div className="result-list">{semanticResults.slice(0, 5).map((result) => <button key={result.id} onClick={() => setSelectedId(result.id)}>{result.filename} <small>{Number((result as DocumentRecord & { score?: number }).score ?? 0).toFixed(2)}</small></button>)}</div>}
        </section>

        <section className="card review-card">
          {!selected ? <div className="empty-state"><span>▧</span><h2>Select a document</h2><p>Choose an item from the queue to inspect extraction results.</p></div> : <>
            <div className="section-heading"><div><p className="eyebrow">REVIEW</p><h2>{selected.filename}</h2></div><span className={`status status-${selected.status}`}>{isProcessing(selected.status) && <span className="spinner" aria-hidden="true" />}{statusLabel(selected.status)}</span></div>
            {selected.error && <div className="error-box">{selected.error}</div>}
            {isProcessing(selected.status) && <div className="processing-box" role="status"><span className="spinner" aria-hidden="true" /><div><strong>{selected.status === "queued" ? "Queued for processing" : "Extracting invoice data"}</strong><span>OCR and AI extraction are running. This view updates automatically.</span></div></div>}
            {!!selected.validation_issues?.length && <div className="issues"><strong>Needs attention · {selected.validation_issues.length}</strong>{selected.validation_issues.map((issue, index) => <p key={`${issue.code}-${index}`}>{issue.message}</p>)}</div>}
            <div className="field-grid">{invoiceFields.map((field) => <label key={field} className="field"><span>{field.replaceAll("_", " ")}</span><input value={corrections[field] ?? ""} onChange={(event) => setCorrections({ ...corrections, [field]: event.target.value })} placeholder="Not extracted" disabled={isProcessing(selected.status)} /></label>)}</div>
            <div className="review-actions"><button className="secondary" onClick={() => void reprocess()} disabled={busy}>Reprocess</button><button className="primary" onClick={() => void saveCorrections()} disabled={busy || isProcessing(selected.status)}>{busy ? <><span className="spinner" aria-hidden="true" /> Working…</> : "Save corrections"}</button></div>
            <LineItemsTable invoice={selected.invoice} processing={isProcessing(selected.status)} />
          </>}
        </section>
      </div>
      <footer>AI-assisted extraction · verify financial data before export or posting</footer>
    </main>
  );
}
