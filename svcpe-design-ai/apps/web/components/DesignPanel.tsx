"use client";
// Right-hand panel for one design version: drawing, calculations, inputs with their sources, quantities, checks.
// Approval needs no stops and a written reason for every warning.
import { useEffect, useState } from "react";
import { api, blobUrl, download, fmtSize, post, type Design, type InputRecord } from "@/lib/api";
import { useShell } from "./Shell";

type Tab = "drawing" | "calculation" | "inputs" | "quantities" | "checks";
const num = (v: number | null) => (v == null ? "" : String(+v.toFixed(3)));
const SOURCE: Record<string, string> = { engineer: "Engineer", file: "From file", photo: "From photo, confirmed", suggested: "Suggested, confirmed", default: "Default", drafted: "Drafted by the assistant" };

function valueText(i: InputRecord): string {
  if (i.text) return i.text.replace(/_/g, " ");
  const v = i.value;
  if (Array.isArray(v) && v.length && typeof v[0] === "object") return (v as { name: string; thickness_mm: number }[]).map((L) => `${L.name} ${L.thickness_mm} mm`).join(" / ");
  if (Array.isArray(v)) return v.join(", ");
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (i.unit === "1 in N") return `1 in ${v}`;
  return `${String(v).replace(/_/g, " ")}${i.unit ? ` ${i.unit}` : ""}`;
}

export default function DesignPanel({ id }: { id: string }) {
  const { openDesign, openInputs, changed, tick } = useShell();
  const [d, setD] = useState<Design | null>(null);
  const [svg, setSvg] = useState<string | null>(null);
  const [sheet, setSheet] = useState(1);
  const [tab, setTab] = useState<Tab>("drawing");
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setErr(null);
    api<Design>(`/designs/${id}`).then((x) => { setD(x); setReasons(x.reasons ?? {}); }).catch((e) => setErr(e.message));
  }, [id, tick]);

  useEffect(() => { setSheet(1); }, [id]);

  useEffect(() => {
    let url: string | null = null;
    blobUrl(`/designs/${id}/preview.svg?sheet=${sheet}`).then((u) => { url = u; setSvg(u); }).catch(() => setSvg(null));
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [id, sheet, tick]);

  const sheets = d?.sheets ?? [];
  function fileLabel(name: string, kind: string): string {
    if (kind === "calc") return "Calc sheet";
    // sheet files are named {design}_v{n}_{sheet number}_{sheet title}.{ext}
    const slug = (t: string) => t.replace(/[^A-Za-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 60).toLowerCase();
    const title = sheets.length > 1 ? sheets.find((t, k) => name.endsWith(`_${k + 1}_${slug(t)}.${kind}`)) : null;
    return title ? `${kind.toUpperCase()} · ${title.charAt(0) + title.slice(1).toLowerCase()}` : kind.toUpperCase();
  }

  const stops = d?.flags.filter((f) => f.level === "stop") ?? [];
  const warnings = d?.flags.filter((f) => f.level === "warning") ?? [];
  const unexplained = warnings.filter((f) => !reasons[f.id]?.trim());

  async function approve() {
    if (unexplained.length) { setTab("checks"); return; }
    setBusy(true); setErr(null);
    try { setD(await post<Design>(`/designs/${id}/approve`, { reasons })); changed(); } catch (e) { setErr((e as Error).message); }
    setBusy(false);
  }

  const tabs: Tab[] = ["drawing", "calculation", "inputs", "quantities", "checks"];
  return (
    <section className="panel">
      <div className="ph">
        <div className="title">{d ? d.title : "Loading…"}</div>
        {d && <span className={`badge ${d.status}`}>v{d.version} · {d.status}</span>}
        <button className="iconbtn" title="Close" onClick={() => openDesign(null)}>×</button>
      </div>
      <div className="tabs">
        {tabs.map((t) => (
          <button key={t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>
            {t[0].toUpperCase() + t.slice(1)}
            {t === "checks" && stops.length + warnings.length > 0 && <span className={`badge ${stops.length ? "error" : "warning"}`}>{stops.length + warnings.length}</span>}
          </button>
        ))}
      </div>
      <div className="pbody" key={tab}>
        {err && <div className="error" style={{ marginBottom: 12, whiteSpace: "pre-wrap" }}>{err}</div>}
        {d && tab === "drawing" && (
          <>
            {sheets.length > 1 && (
              <div className="seg">
                {sheets.map((t, k) => (
                  <button key={k} className={sheet === k + 1 ? "on" : ""} onClick={() => setSheet(k + 1)}>
                    {t.charAt(0) + t.slice(1).toLowerCase()}
                  </button>
                ))}
              </div>
            )}
            {svg ? <img className="drawing" src={svg} alt={sheets[sheet - 1] ?? "Section preview"} /> : <div className="muted">Preview unavailable</div>}
            {d.level === "drafted" && <div className="stamp">NOT ENGINEERED · drafted from a description; check every dimension</div>}
            <p className="muted" style={{ fontSize: 13 }}>{d.summary}</p>
            {d.results_table.length > 0 && (
              <table className="qty"><tbody>{d.results_table.map(([k, v]) => <tr key={k}><td>{k}</td><td className="n"><b>{v}</b></td></tr>)}</tbody></table>
            )}
          </>
        )}
        {d && tab === "calculation" && (
          d.calc.length === 0 ? <p className="muted">No calculations for this version.</p> : (
            <ol className="calc">
              {d.calc.map((s, i) => (
                <li key={i}>
                  <div className="ct">{s.title}</div>
                  {s.formula && <div className="cf">{s.formula}</div>}
                  {s.working && <div className="cw">{s.working}</div>}
                  {s.table && s.table.length > 1 && (
                    <div className="ctable">
                      <table>
                        <thead><tr>{s.table[0].map((h, k) => <th key={k}>{h}</th>)}</tr></thead>
                        <tbody>{s.table.slice(1).map((r, j) => <tr key={j}>{r.map((c, k) => <td key={k}>{c}</td>)}</tr>)}</tbody>
                      </table>
                    </div>
                  )}
                  {s.result && <div className="cr">{s.result}</div>}
                  {s.ref && <div className="cref">{s.ref}</div>}
                </li>
              ))}
            </ol>
          )
        )}
        {d && tab === "inputs" && (
          d.inputs.length === 0 ? <p className="muted">This version was made before inputs were recorded.</p> : (
            <>
              <table className="qty">
                <thead><tr><th>Input</th><th>Value</th><th>Source</th></tr></thead>
                <tbody>
                  {d.inputs.map((i) => (
                    <tr key={i.id}><td>{i.label}</td><td>{valueText(i)}</td>
                      <td><span className={`src ${i.source}`} title={i.basis}>{SOURCE[i.source] ?? i.source}</span>{i.basis && <div className="muted" style={{ fontSize: 12 }}>{i.basis}</div>}</td></tr>
                  ))}
                </tbody>
              </table>
              {d.status === "draft" && d.chat_id && (
                <button className="btn" style={{ marginTop: 12 }} onClick={() => openInputs(d.chat_id, d.design_type)}>Edit inputs</button>
              )}
            </>
          )
        )}
        {d && tab === "quantities" && (
          <table className="qty">
            <thead><tr><th>Item</th><th>Nos</th><th>L</th><th>B</th><th>D</th><th style={{ textAlign: "right" }}>Qty</th></tr></thead>
            <tbody>
              {d.quantities.map((q, i) => (
                <tr key={i}>
                  <td>{q.item}{q.note && <div className="muted" style={{ fontSize: 12 }}>{q.note}</div>}</td>
                  <td className="n">{num(q.nos)}</td><td className="n">{num(q.length_m)}</td>
                  <td className="n">{num(q.breadth_m)}</td><td className="n">{num(q.depth_m)}</td>
                  <td className="n"><b>{num(q.qty)}</b> {q.unit}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {d && tab === "checks" && (
          <div className="notes">
            <div className="checks">
              {d.flags.length === 0 && <div className="check info">All checks passed.</div>}
              {d.flags.map((f) => (
                <div key={f.id} className={`check ${f.level === "stop" ? "error" : f.level === "warning" ? "warning" : "info"}`}>
                  <b>{f.level === "stop" ? "Stop" : f.level === "warning" ? "Warning" : "Note"}</b> · {f.message}
                  <small>{f.layer === "profile" ? `Profile: ${f.profile}` : "Universal check"} · {f.source}</small>
                  {f.level === "warning" && (
                    d.status === "draft" ? (
                      <textarea className="reason" placeholder="Reason for accepting this (required to approve)" value={reasons[f.id] ?? ""}
                        onChange={(e) => setReasons((r) => ({ ...r, [f.id]: e.target.value }))} />
                    ) : reasons[f.id] ? <div className="given">Reason: {reasons[f.id]}</div> : null
                  )}
                </div>
              ))}
            </div>
            {d.rationale && <><h4>Rationale</h4><p style={{ margin: 0 }}>{d.rationale}</p></>}
            {d.refs.length > 0 && <><h4>Past designs used</h4><p style={{ margin: 0 }}>{d.refs.join(", ")}</p></>}
            <h4>Made by</h4>
            <p style={{ margin: 0 }}>{d.created_by === "ai" ? "Design assistant" : "Engineer"}, {new Date(d.created_at).toLocaleString()}
              {d.engine_version && <span className="muted"> · engine {d.engine_version}</span>}</p>
          </div>
        )}
      </div>
      {d && (
        <div className="pfoot">
          {d.status === "approved" ? (
            (d.files ?? []).map((f) => (
              <button key={f.id} className="btn" onClick={() => download(f)} title={f.filename}>⤓ {fileLabel(f.filename, f.kind)} <span className="muted">{fmtSize(f.size)}</span></button>
            ))
          ) : (
            <button className="btn primary" disabled={busy || stops.length > 0 || d.status === "superseded"} onClick={approve}
              title={stops.length ? "Fix the stops first (change the inputs and run again)" : "Approve and issue DXF + PDF drawings and the calculation sheet"}>
              {busy ? "Issuing drawings…" : "Approve & issue drawings"}
            </button>
          )}
          <span className="muted" style={{ fontSize: 12.5, marginLeft: "auto" }}>
            {stops.length ? `${stops.length} stop${stops.length > 1 ? "s" : ""} to fix`
              : d.status === "draft" && unexplained.length ? `${unexplained.length} warning${unexplained.length > 1 ? "s" : ""} need${unexplained.length > 1 ? "" : "s"} a reason`
                : warnings.length ? `${warnings.length} warning${warnings.length > 1 ? "s" : ""}` : "Checks passed"}
          </span>
        </div>
      )}
    </section>
  );
}
