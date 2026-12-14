"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import LineItemsTable from "@/components/LineItemsTable";
import { DocumentRecord, apiFetch, fieldHint, fieldText, invoiceFields, statusLabel } from "@/lib/api";

type InvoiceFilter = "all" | "completed" | "needs_review";

const extractedStatuses = new Set(["completed", "needs_review"]);

export default function InvoicesPage() {
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [selected, setSelected] = useState<DocumentRecord | null>(null);
  const [filter, setFilter] = useState<InvoiceFilter>("all");
  const [keyword, setKeyword] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchInvoices = useCallback(async (showLoading = false) => {
    if (showLoading) setLoading(true);
    try {
      const records = await apiFetch<DocumentRecord[]>("/documents?limit=200");
      const invoices = records.filter((document) => extractedStatuses.has(document.status));
      setDocuments(invoices);
      setSelected((current) => {
        if (current) {
          const refreshed = invoices.find((document) => document.id === current.id);
          if (refreshed) return refreshed;
        }
        return invoices[0] ?? null;
      });
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load invoices.");
    } finally {
      if (showLoading) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchInvoices(true);
    const interval = window.setInterval(() => void fetchInvoices(false), 5000);
    return () => window.clearInterval(interval);
  }, [fetchInvoices]);

  const visible = useMemo(() => {
    const term = keyword.trim().toLowerCase();
    return documents
      .filter((document) => filter === "all" || document.status === filter)
      .filter((document) => {
        if (!term) return true;
        const haystack = [document.filename, ...invoiceFields.map((field) => fieldText(document.invoice?.[field]))].join(" ").toLowerCase();
        return haystack.includes(term);
      });
  }, [documents, filter, keyword]);

  const completedCount = documents.filter((document) => document.status === "completed").length;
  const reviewCount = documents.filter((document) => document.status === "needs_review").length;

  return (
    <main className="shell">
      <header className="page-head">
        <div>
          <p className="eyebrow">EXTRACTED RECORDS</p>
          <h1>Invoices</h1>
          <p className="page-sub">Every processed invoice with its validation status, extracted fields, and line items.</p>
        </div>
        <div className="page-head-actions">
          <span className="count-chip">{documents.length} invoices</span>
          <button className="icon-button" onClick={() => void fetchInvoices(true)} aria-label="Refresh invoices">↻</button>
        </div>
      </header>
      {error && <div className="error-box">{error}</div>}

      <div className="invoices-layout">
        <section className="card invoice-list-card">
          <div className="filter-row">
            <div className="filter-tabs" role="tablist" aria-label="Invoice status">
              <button type="button" className={filter === "all" ? "filter-tab active" : "filter-tab"} onClick={() => setFilter("all")}>All <span>{documents.length}</span></button>
              <button type="button" className={filter === "completed" ? "filter-tab active" : "filter-tab"} onClick={() => setFilter("completed")}>Completed <span>{completedCount}</span></button>
              <button type="button" className={filter === "needs_review" ? "filter-tab active" : "filter-tab"} onClick={() => setFilter("needs_review")}>Needs review <span>{reviewCount}</span></button>
            </div>
            <input className="filter-input" value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="Search invoice, supplier, or file" />
          </div>

          {loading ? (
            <p className="empty">Loading invoices…</p>
          ) : visible.length === 0 ? (
            <div className="empty-state compact">
              <span>▧</span>
              <h2>No invoices here</h2>
              <p>{documents.length ? "No invoices match this filter." : "Process a document in the workspace and it will appear here."}</p>
              {!documents.length && <Link className="secondary button-link" href="/">Go to workspace</Link>}
            </div>
          ) : (
            <div className="invoice-table">
              <div className="invoice-table-head" aria-hidden="true"><span>Invoice</span><span>Supplier</span><span>Date</span><span>Total</span><span>Status</span></div>
              {visible.map((document) => (
                <button type="button" key={document.id} className={`invoice-row ${selected?.id === document.id ? "selected" : ""}`} onClick={() => setSelected(document)}>
                  <span className="invoice-main"><strong>{fieldText(document.invoice?.invoice_number)}</strong><small>{document.filename}</small></span>
                  <span>{fieldText(document.invoice?.supplier_name)}</span>
                  <span>{fieldText(document.invoice?.invoice_date)}</span>
                  <span className="invoice-total">{fieldText(document.invoice?.total)}<small>{fieldText(document.invoice?.currency) !== "—" ? fieldText(document.invoice?.currency) : ""}</small></span>
                  <span className={`status status-${document.status}`}>{statusLabel(document.status)}</span>
                </button>
              ))}
            </div>
          )}
        </section>

        <section className="card invoice-detail-card">
          {!selected ? (
            <div className="empty-state"><span>▧</span><h2>Select an invoice</h2><p>Choose a record to inspect its extracted fields and line items.</p></div>
          ) : (
            <>
              <div className="section-heading"><div><p className="eyebrow">INVOICE DETAIL</p><h2>{selected.filename}</h2></div><span className={`status status-${selected.status}`}>{statusLabel(selected.status)}</span></div>
              {selected.error && <div className="error-box">{selected.error}</div>}
              {!!selected.validation_issues?.length && <div className="issues"><strong>Needs attention · {selected.validation_issues.length}</strong>{selected.validation_issues.map((issue, index) => <p key={`${issue.code}-${index}`}>{issue.message}</p>)}</div>}
              <div className="detail-grid">
                {invoiceFields.map((field) => (
                  <div key={field} className="detail-field" title={fieldHint(selected.invoice?.[field])}>
                    <span>{field.replaceAll("_", " ")}</span>
                    <strong>{fieldText(selected.invoice?.[field])}</strong>
                  </div>
                ))}
              </div>
              <LineItemsTable invoice={selected.invoice} />
              <div className="review-actions"><Link className="primary button-link" href={`/?document=${selected.id}`}>Open in workspace</Link></div>
            </>
          )}
        </section>
      </div>
    </main>
  );
}
