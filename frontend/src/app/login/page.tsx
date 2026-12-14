"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";

type Mode = "login" | "register";

export default function LoginPage() {
  const router = useRouter();
  const { status, login, register } = useAuth();
  const [mode, setMode] = useState<Mode>("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const requested = new URLSearchParams(window.location.search).get("next") ?? "";
    setNext(requested);
  }, []);

  const target = next.startsWith("/") && !next.startsWith("//") ? next : "/";

  useEffect(() => {
    if (status === "authenticated") {
      router.replace(target);
    }
  }, [status, router, target]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "login") {
        await login(username, password);
      } else {
        await register(username, password);
      }
      router.replace(target);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Unable to sign in. Try again.");
    } finally {
      setBusy(false);
    }
  }

  function switchMode(nextMode: Mode) {
    setMode(nextMode);
    setError("");
  }

  if (status === "loading") {
    return (
      <main className="auth-shell">
        <section className="auth-card card">
          <p className="empty">Checking session…</p>
        </section>
      </main>
    );
  }

  return (
    <main className="auth-shell">
      <section className="auth-card card">
        <p className="eyebrow">ACCOUNT</p>
        <h1>{mode === "login" ? "Sign in" : "Create account"}</h1>
        <p className="auth-sub">Use a username and password. No email is required.</p>

        <div className="auth-tabs" role="tablist" aria-label="Sign in or create account">
          <button type="button" className={mode === "login" ? "auth-tab active" : "auth-tab"} onClick={() => switchMode("login")}>Sign in</button>
          <button type="button" className={mode === "register" ? "auth-tab active" : "auth-tab"} onClick={() => switchMode("register")}>Create account</button>
        </div>

        <form className="auth-form" onSubmit={(event) => void submit(event)}>
          <label className="field"><span>Username</span><input value={username} onChange={(event) => setUsername(event.target.value)} autoComplete="username" placeholder="3-32 letters, numbers, . _ -" required /></label>
          <label className="field"><span>Password</span><input type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete={mode === "login" ? "current-password" : "new-password"} placeholder="At least 8 characters" required /></label>
          {error && <div className="auth-error" role="alert">{error}</div>}
          <button className="primary auth-submit" disabled={busy}>{busy ? <><span className="spinner" aria-hidden="true" /> Working…</> : mode === "login" ? "Sign in" : "Create account"}</button>
        </form>
      </section>
    </main>
  );
}
