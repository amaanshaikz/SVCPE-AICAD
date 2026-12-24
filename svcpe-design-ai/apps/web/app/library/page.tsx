"use client";
// Every drawing generated in the organisation, newest first. Click a drawing to open it in the panel.
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, blobUrl, download, type GenFile, type LibraryGroup } from "@/lib/api";
import { useShell } from "@/components/Shell";

function Thumb({ file }: { file?: GenFile }) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!file) return;
    let u: string | null = null;
    blobUrl(`/files/${file.id}?inline=true`).then((x) => { u = x; setUrl(x); }).catch(() => {});
    return () => { if (u) URL.revokeObjectURL(u); };
  }, [file]);
  return url ? <img src={url} alt="" /> : <span className="muted">⌗</span>;
}

export default function Library() {
  const { openDesign, tick } = useShell();
  const [q, setQ] = useState("");
  const [groups, setGroups] = useState<LibraryGroup[] | null>(null);

  useEffect(() => {
    const t = setTimeout(() => api<LibraryGroup[]>(`/library?q=${encodeURIComponent(q)}`).then(setGroups).catch(() => setGroups([])), 200);
    return () => clearTimeout(t);
  }, [q, tick]);

  return (
    <div className="scroll">
      <div className="lib">
        <h1>Library</h1>
        <input className="search" placeholder="Search drawings…" value={q} onChange={(e) => setQ(e.target.value)} />
        {groups && groups.length === 0 && <p className="muted">No drawings yet. Approve a design in a chat to generate its DXF and PDF here.</p>}
        <div className="grid">
          {groups?.map((g) => (
            <div key={g.design_id ?? g.files[0].id} className="lcard">
              <div className="img" onClick={() => g.design_id && openDesign(g.design_id)}><Thumb file={g.files.find((f) => f.kind === "svg")} /></div>
              <div className="body">
                <div className="t">{g.title ?? g.files[0].filename} {g.version && <span className="badge approved">v{g.version}</span>}</div>
                <div className="muted" style={{ fontSize: 12.5 }}>{new Date(g.created_at).toLocaleDateString()}{g.chat_title ? ` · ${g.chat_title}` : ""}</div>
              </div>
              <div className="acts">
                {g.files.filter((f) => f.kind !== "svg").map((f) => <button key={f.id} className="btn" onClick={() => download(f)}>⤓ {f.kind === "calc" ? "Calc sheet" : f.kind.toUpperCase()}</button>)}
                {g.chat_id && <Link className="btn" href={`/c/${g.chat_id}`}>Open chat</Link>}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
