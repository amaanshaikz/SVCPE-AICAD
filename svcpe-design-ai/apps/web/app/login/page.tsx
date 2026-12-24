"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { supabase } from "@/lib/auth";

export default function Login() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!supabase) return <div className="login"><h1>SVCPE Design AI</h1><p>Sign-in is off (dev mode). <a href="/" style={{ color: "var(--accent)" }}>Open the app</a>.</p></div>;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(null);
    const { error } = await supabase!.auth.signInWithPassword({ email, password });
    setBusy(false);
    if (error) setErr(error.message); else router.replace("/");
  }

  return (
    <form className="login" onSubmit={submit}>
      <h1>Sign in</h1>
      <input type="email" placeholder="Work email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
      <input type="password" placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} required />
      {err && <div className="error" style={{ marginBottom: 10 }}>{err}</div>}
      <button className="btn primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      <p className="muted" style={{ fontSize: 12.5, marginBottom: 0 }}>Accounts are created by the SVCPE admin in Supabase.</p>
    </form>
  );
}
