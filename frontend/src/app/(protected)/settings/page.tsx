"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { OwnProviderName, ProviderSettings, apiFetch, providerNames } from "@/lib/api";

type Mode = "builtin" | "own";

type ProviderForm = {
  mode: Mode;
  provider: OwnProviderName;
  apiKey: string;
  model: string;
  baseUrl: string;
};

export default function SettingsPage() {
  const [settings, setSettings] = useState<ProviderSettings | null>(null);
  const [form, setForm] = useState<ProviderForm>({ mode: "builtin", provider: "deepseek", apiKey: "", model: "", baseUrl: "" });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [loadError, setLoadError] = useState("");

  const apply = useCallback((next: ProviderSettings, providerOverride?: OwnProviderName) => {
    const provider = providerOverride ?? next.provider ?? "deepseek";
    const entry = next.providers[provider];
    setSettings(next);
    setForm({
      mode: next.mode,
      provider,
      apiKey: "",
      model: entry?.model ?? "",
      baseUrl: entry?.base_url ?? "",
    });
  }, []);

  const load = useCallback(async () => {
    try {
      const next = await apiFetch<ProviderSettings>("/settings/providers");
      apply(next);
      setLoadError("");
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : "Could not load provider settings.");
    }
  }, [apply]);

  useEffect(() => {
    void load();
  }, [load]);

  function changeMode(mode: Mode) {
    if (mode === "builtin") {
      setForm((current) => ({ ...current, mode }));
      return;
    }
    const provider = settings?.provider ?? form.provider;
    const entry = settings?.providers[provider];
    setForm({ mode, provider, apiKey: "", model: entry?.model ?? "", baseUrl: entry?.base_url ?? "" });
  }

  function chooseProvider(provider: OwnProviderName) {
    const entry = settings?.providers[provider];
    setForm((current) => ({ ...current, provider, apiKey: "", model: entry?.model ?? "", baseUrl: entry?.base_url ?? "" }));
  }

  async function save(event?: FormEvent) {
    event?.preventDefault();
    if (!settings) return;
    const canUsePlatformFallback = form.provider === "deepseek" && Boolean(settings.builtin.available);
    const usingFallback = canUsePlatformFallback && !form.apiKey.trim() && !settings.providers[form.provider]?.api_key_configured;
    if (form.mode === "own") {
      const entry = settings.providers[form.provider];
      if (form.provider !== "ollama" && !form.apiKey.trim() && !entry?.api_key_configured && !canUsePlatformFallback) {
        setMessage(`Enter an API key for ${form.provider} before saving.`);
        return;
      }
    }
    setBusy(true);
    setMessage("");
    try {
      if (form.mode === "builtin") {
        const next = await apiFetch<ProviderSettings>("/settings/providers", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ mode: "builtin" }),
        });
        apply(next, form.provider);
        setMessage("Saved. New documents will use the platform DeepSeek key.");
      } else {
        const entry: Record<string, string> = {};
        if (form.apiKey.trim()) entry.api_key = form.apiKey.trim();
        entry.model = form.model.trim();
        entry.base_url = form.baseUrl.trim();
        const next = await apiFetch<ProviderSettings>("/settings/providers", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            mode: "own",
            provider: form.provider,
            providers: { [form.provider]: entry },
          }),
        });
        apply(next, form.provider);
        setMessage(usingFallback ? "Saved. New documents will use the platform DeepSeek key with your built-in quota." : `Saved. New documents will use your ${form.provider} key.`);
      }
      setLoadError("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not save provider settings.");
    } finally {
      setBusy(false);
    }
  }

  const builtin = settings?.builtin;
  const usage = builtin?.usage;
  const selectedProvider = settings?.providers[form.provider];
  const platformFallbackAvailable = form.provider === "deepseek" && Boolean(builtin?.available);
  const usingPlatformFallback = platformFallbackAvailable && !selectedProvider?.api_key_configured && !form.apiKey.trim();
  const dailyPercent = builtin && builtin.daily_limit > 0
    ? Math.min(100, Math.round(((usage?.daily_used ?? 0) / builtin.daily_limit) * 100))
    : 0;
  const minutePercent = builtin && builtin.per_minute_limit > 0
    ? Math.min(100, Math.round(((usage?.minute_used ?? 0) / builtin.per_minute_limit) * 100))
    : 0;
  const keyPlaceholder = selectedProvider?.api_key_configured
    ? `Configured (${selectedProvider.api_key_hint ?? "saved"}) — leave blank to keep`
    : form.provider === "deepseek" && builtin?.available
      ? "Optional — platform DeepSeek key will be used"
      : form.provider === "ollama"
        ? "Optional for local Ollama"
        : "Paste API key";
  const ownReady = form.provider === "ollama" || Boolean(selectedProvider?.api_key_configured) || platformFallbackAvailable || Boolean(form.apiKey.trim());
  const ready = form.mode === "builtin" ? Boolean(builtin?.available) : ownReady;

  if (!settings && !loadError) {
    return (
      <main className="shell">
        <p className="empty">Loading provider settings…</p>
      </main>
    );
  }

  return (
    <main className="shell">
      <header className="page-head">
        <div>
          <p className="eyebrow">CONFIGURATION</p>
          <h1>Provider settings</h1>
          <p className="page-sub">Use the platform DeepSeek key with a daily quota, or save your own DeepSeek, Groq, or Ollama credentials.</p>
        </div>
        <span className={`provider-state ${ready ? "ready" : "missing"}`}>
          {form.mode === "builtin"
            ? (builtin?.available ? "Built-in ready" : "Built-in unavailable")
            : selectedProvider?.api_key_configured
              ? "Own key ready"
              : platformFallbackAvailable
                ? "Platform fallback"
                : "Key required"}
        </span>
      </header>
      {loadError && <div className="error-box">{loadError}</div>}

      {settings && (
        <section className="card settings-card">
          <div className="mode-toggle" role="group" aria-label="Provider mode">
            <button type="button" className={form.mode === "builtin" ? "mode-option active" : "mode-option"} onClick={() => changeMode("builtin")} disabled={!builtin?.available}>
              <strong>Platform built-in</strong>
              <span>DeepSeek · {builtin ? `${builtin.daily_limit}/day` : "limited"}</span>
            </button>
            <button type="button" className={form.mode === "own" ? "mode-option active" : "mode-option"} onClick={() => changeMode("own")}>
              <strong>My own API key</strong>
              <span>DeepSeek · Groq · Ollama</span>
            </button>
          </div>

          {builtin && usage && (
            <div className="usage-card">
              <div className="usage-heading">
                <div><p className="eyebrow">PLATFORM QUOTA</p><h3>Built-in DeepSeek</h3></div>
                <span className={builtin.available ? "provider-state ready" : "provider-state missing"}>{builtin.available ? "Available" : "Key not configured"}</span>
              </div>
              <div className="usage-grid">
                <div className="usage-block">
                  <div className="usage-meta"><span>Today</span><strong>{usage.daily_used} / {builtin.daily_limit}</strong></div>
                  <div className="usage-meter"><div className="usage-bar" style={{ width: `${dailyPercent}%` }} /></div>
                  <p className="usage-note">{usage.daily_remaining} remaining · resets {new Date(usage.day_resets_at).toLocaleString()}</p>
                </div>
                <div className="usage-block">
                  <div className="usage-meta"><span>This minute</span><strong>{usage.minute_used} / {builtin.per_minute_limit}</strong></div>
                  <div className="usage-meter"><div className="usage-bar" style={{ width: `${minutePercent}%` }} /></div>
                  <p className="usage-note">{usage.minute_remaining} remaining · resets {new Date(usage.minute_resets_at).toLocaleString()}</p>
                </div>
              </div>
              {!builtin.available && <p className="settings-warning">The platform DeepSeek key is not configured. Save your own key to extract documents.</p>}
            </div>
          )}

          {form.mode === "own" ? (
            <form className="provider-form settings-form" onSubmit={(event) => void save(event)}>
              <label className="field"><span>Provider</span><select value={form.provider} onChange={(event) => chooseProvider(event.target.value as OwnProviderName)} disabled={busy}>{providerNames.map((name) => <option key={name} value={name}>{name}</option>)}</select></label>
              <label className="field"><span>API key</span><input type="password" value={form.apiKey} onChange={(event) => setForm({ ...form, apiKey: event.target.value })} placeholder={keyPlaceholder} autoComplete="off" disabled={busy} /></label>
              <label className="field"><span>Model</span><input value={form.model} onChange={(event) => setForm({ ...form, model: event.target.value })} placeholder="Provider default" disabled={busy} /></label>
              <label className="field"><span>Base URL</span><input value={form.baseUrl} onChange={(event) => setForm({ ...form, baseUrl: event.target.value })} placeholder="Provider default" disabled={busy} /></label>
              {usingPlatformFallback && <p className="provider-fallback-hint">No user key saved for DeepSeek. The platform DeepSeek key will be used with your built-in quota. The platform model and base URL are server-configured.</p>}
              <div className="provider-actions">
                <span className="muted">{usingPlatformFallback ? "Platform fallback usage counts toward your built-in quota." : "Own-key usage has no app-imposed quota."}</span>
                <button className="primary" disabled={busy}>{busy ? <><span className="spinner" aria-hidden="true" /> Saving…</> : "Save provider"}</button>
              </div>
              {message && <p className="provider-message" role="status">{message}</p>}
            </form>
          ) : (
            <>
              <div className="provider-actions settings-actions">
                <span className="muted">Each document extracted with the built-in key counts toward your quota.</span>
                <button className="primary" type="button" onClick={() => void save()} disabled={busy || !builtin?.available}>{busy ? <><span className="spinner" aria-hidden="true" /> Saving…</> : "Use platform key"}</button>
              </div>
              {message && <p className="provider-message" role="status">{message}</p>}
            </>
          )}

          <p className="settings-note">Your own keys are encrypted at rest in MongoDB and never returned in full by the API. The platform key is server-managed. Changing <code>APP_ENCRYPTION_KEY</code> requires users to re-save their keys.</p>
        </section>
      )}
    </main>
  );
}
