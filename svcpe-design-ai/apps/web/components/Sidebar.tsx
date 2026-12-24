"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { supabase } from "@/lib/auth";
import { useShell } from "./Shell";

type Me = { name: string; email: string; auth_mode: string; role: string };

export default function Sidebar() {
  const { chats, refreshChats } = useShell();
  const path = usePathname();
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  useEffect(() => { api<Me>("/me").then(setMe).catch(() => {}); }, []);

  async function remove(id: string) {
    if (!confirm("Delete this chat? Approved drawings stay in the Library.")) return;
    await api(`/chats/${id}`, { method: "DELETE" });
    await refreshChats();
    if (path === `/c/${id}`) router.push("/");
  }

  const initials = (me?.name || me?.email || "?").split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  return (
    <aside className="sidebar">
      <div className="brand"><div className="logo">SV</div>SVCPE Design AI</div>
      <Link href="/" className={`navbtn ${path === "/" ? "active" : ""}`}><span className="ic">＋</span>New chat</Link>
      <Link href="/library" className={`navbtn ${path === "/library" ? "active" : ""}`}><span className="ic">▤</span>Library</Link>
      {me?.role === "admin" && <Link href="/admin" className={`navbtn ${path === "/admin" ? "active" : ""}`}><span className="ic">⚙</span>Admin</Link>}
      <div className="side-label">Recents</div>
      <nav className="chatlist">
        {chats.map((c) => (
          <Link key={c.id} href={`/c/${c.id}`} className={`chatlink ${path === `/c/${c.id}` ? "active" : ""}`} title={c.title}>
            <span>{c.title}</span>
            <button className="x" title="Delete chat" onClick={(e) => { e.preventDefault(); remove(c.id); }}>×</button>
          </Link>
        ))}
        {chats.length === 0 && <div className="muted" style={{ fontSize: 13, padding: "4px 10px" }}>No chats yet</div>}
      </nav>
      <div className="user">
        <div className="avatar">{initials}</div>
        <div style={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis" }}>{me?.name || me?.email}</div>
        {supabase && <button className="navbtn" style={{ width: "auto", fontSize: 12 }} onClick={() => supabase!.auth.signOut()}>Sign out</button>}
      </div>
    </aside>
  );
}
