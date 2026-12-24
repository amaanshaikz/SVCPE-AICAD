"use client";
// Right-hand panel: the design inputs of a chat for one design type. Shows where each value came from, what is
// missing, and what needs confirming; the engineer edits, confirms and runs the design from here.
import { useEffect, useMemo, useState } from "react";
import { api, ApiError, importTable, post, put, type Design, type InputSpec, type InputsForm, type Layer } from "@/lib/api";
import { useShell } from "./Shell";

const MATERIALS = ["concrete", "lean_concrete", "bituminous", "granular", "sand", "stone_chips", "gravel", "earth", "masonry"];
const SOURCE: Record<string, string> = {
  engineer: "Engineer", file: "From file", photo: "Read from photo", suggested: "Suggested", default: "Default", drafted: "Drafted by the assistant",
};
type Draft = Record<string, unknown>;

function show(v: unknown): string {
  if (v === null || v === undefined) return "";
  if (Array.isArray(v)) return v.join(", ");
  return String(v);
}

type Row = Record<string, unknown>;

/** Rows of a table input (survey levels, inflows): edit cells, paste from a spreadsheet, or import a file. */
function TableInput({ spec, value, busy, onChange, onImport }: {
  spec: InputSpec; value: unknown; busy: boolean;
  onChange: (v: unknown) => void; onImport: (file: File, offset?: number) => Promise<string | null>;
}) {
  const [paste, setPaste] = useState(false);
  const [ask, setAsk] = useState<{ file: File; msg: string } | null>(null);
  const [offset, setOffset] = useState("");
  const pasted = typeof value === "string";
  const rows = (Array.isArray(value) ? value : []) as Row[];
  const cols = spec.columns;
  const blank = () => Object.fromEntries(cols.map((c) => [c.id, ""]));

  async function load(file: File, off?: number) {
    const msg = await onImport(file, off);
    if (msg && /several offsets/.test(msg)) setAsk({ file, msg: msg.replace(/^.*?: /, "") });
    else setAsk(null);
  }

  return (
    <div className="tbl">
      {pasted || paste ? (
        <textarea rows={6} value={pasted ? (value as string) : ""} disabled={busy}
          placeholder={`Paste rows from a spreadsheet or survey sheet: ${cols.map((c) => c.label.toLowerCase()).join(", ")}. A header row is fine.`}
          onChange={(e) => onChange(e.target.value)} />
      ) : rows.length > 0 && (
        <div className="tscroll">
          <table>
            <thead><tr>{cols.map((c) => <th key={c.id}>{c.label}{c.unit ? ` (${c.unit})` : ""}</th>)}<th /></tr></thead>
            <tbody>
              {rows.map((r, k) => (
                <tr key={k}>
                  {cols.map((c) => (
                    <td key={c.id}>
                      {c.choices ? (
                        <select value={show(r[c.id])} disabled={busy}
                          onChange={(e) => onChange(rows.map((x, j) => (j === k ? { ...x, [c.id]: e.target.value } : x)))}>
                          <option value="">…</option>
                          {c.choices.map((o) => <option key={o} value={o}>{o.replace(/_/g, " ")}</option>)}
                        </select>
                      ) : (
                        <input className={c.kind === "text" ? "" : "num"} value={show(r[c.id])} disabled={busy}
                          onChange={(e) => onChange(rows.map((x, j) => (j === k ? { ...x, [c.id]: e.target.value } : x)))} />
                      )}
                    </td>
                  ))}
                  <td><button className="iconbtn" title="Remove row" disabled={busy} onClick={() => onChange(rows.filter((_, j) => j !== k))}>×</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="tactions">
        {!pasted && !paste && <button className="btn small" disabled={busy} onClick={() => onChange([...rows, blank()])}>+ Row</button>}
        <button className="btn small" disabled={busy} onClick={() => { if (pasted) onChange(rows.length ? rows : null); setPaste(!(pasted || paste)); }}>
          {pasted || paste ? "Back to rows" : "Paste rows"}
        </button>
        <label className={`btn small ${busy ? "disabled" : ""}`}>
          Import file…
          <input type="file" hidden accept=".csv,.tsv,.txt,.xlsx,.xlsm" disabled={busy}
            onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) { setPaste(false); load(f); } }} />
        </label>
        <span className="muted">{pasted ? "read when you save" : `${rows.length} row${rows.length === 1 ? "" : "s"}`}</span>
      </div>
      {ask && (
        <div className="offask">
          <span>{ask.msg}</span>
          <input className="num" type="number" step="any" placeholder="offset, m" value={offset} onChange={(e) => setOffset(e.target.value)} />
          <button className="btn small primary" disabled={busy || offset === ""} onClick={() => load(ask.file, Number(offset))}>Import</button>
        </div>
      )}
    </div>
  );
}

export default function InputsPanel({ chatId, type }: { chatId: string; type: string }) {
  const { openDesign, changed, tick } = useShell();
  const [form, setForm] = useState<InputsForm | null>(null);
  const [draft, setDraft] = useState<Draft>({});
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setErr(null);
    api<InputsForm>(`/chats/${chatId}/inputs/${type}`).then((f) => { setForm(f); setDraft({}); }).catch((e) => setErr(e.message));
  }, [chatId, type, tick]);

  const groups = useMemo(() => {
    const g: [string, InputSpec[]][] = [];
    for (const i of form?.inputs ?? []) {
      if (!i.active) continue;
      const last = g[g.length - 1];
      if (last && last[0] === i.group) last[1].push(i); else g.push([i.group, [i]]);
    }
    return g;
  }, [form]);

  const dirty = Object.keys(draft).length > 0;

  function parse(i: InputSpec, raw: unknown): unknown {
    if (raw === "" || raw === undefined) return null;
    if (i.kind === "number" || i.kind === "integer") return Number(raw);
    if (i.kind === "list") return String(raw).split(",").map((x) => x.trim()).filter(Boolean);
    if (i.kind === "numbers" && typeof raw === "string" && !raw.trim()) return null;
    if (i.kind === "table" && Array.isArray(raw) && raw.length === 0) return null;
    return raw;   // numbers and pasted tables are read on the server (0+020 chainages, spreadsheet text)
  }

  async function save(values: Draft, confirm: string[] = []) {
    if (!form) return;
    setBusy(true); setErr(null);
    try {
      const payload: Record<string, unknown> = {};
      for (const [k, raw] of Object.entries(values)) {
        const spec = form.inputs.find((x) => x.id === k)!;
        payload[k] = parse(spec, raw);
      }
      setForm(await put<InputsForm>(`/chats/${chatId}/inputs/${type}`, { values: payload, confirm }));
      setDraft({});
      changed();
    } catch (e) { setErr((e as Error).message); }
    setBusy(false);
  }

  async function run() {
    setBusy(true); setErr(null);
    try { const d = await post<Design>(`/chats/${chatId}/designs`, { design_type: type }); changed(); openDesign(d.id); }
    catch (e) { setErr((e as Error).message); }
    setBusy(false);
  }

  async function importFile(i: InputSpec, file: File, offset?: number): Promise<string | null> {
    setBusy(true); setErr(null);
    try {
      setForm(await importTable<InputsForm>(chatId, type, i.id, file, offset));
      setDraft((d) => { const n = { ...d }; delete n[i.id]; return n; });
      changed();
      setBusy(false);
      return null;
    } catch (e) {
      const msg = (e as Error).message;
      if (!(e instanceof ApiError && /several offsets/.test(msg))) setErr(msg);
      setBusy(false);
      return msg;
    }
  }

  const set = (i: InputSpec, v: unknown, now = false) => {
    if (now) save({ ...draft, [i.id]: v });
    else setDraft((d) => ({ ...d, [i.id]: v }));
  };
  const value = (i: InputSpec) => (i.id in draft ? draft[i.id] : i.record?.value ?? null);

  function control(i: InputSpec) {
    const v = value(i);
    if (i.kind === "choice") return (
      <select value={show(v)} onChange={(e) => set(i, e.target.value || null, true)} disabled={busy}>
        <option value="">Choose…</option>
        {(i.choices ?? []).map((c) => <option key={c} value={c}>{c.replace(/_/g, " ")}</option>)}
      </select>
    );
    if (i.kind === "bool") return (
      <select value={v === null ? "" : v ? "yes" : "no"} onChange={(e) => set(i, e.target.value === "" ? null : e.target.value === "yes", true)} disabled={busy}>
        <option value="">Choose…</option><option value="yes">Yes</option><option value="no">No</option>
      </select>
    );
    if (i.kind === "drawing") {
      const dr = v as { title?: string; entities?: unknown[] } | null;
      return <span className="muted">{dr ? `${dr.title ?? "Drawing"}: ${dr.entities?.length ?? 0} elements (drafted by the assistant; ask it for changes)` : "Not drafted yet"}</span>;
    }
    if (i.kind === "table") return (
      <TableInput spec={i} value={v} busy={busy} onChange={(x) => set(i, x)} onImport={(f, off) => importFile(i, f, off)} />
    );
    if (i.kind === "layers") {
      const rows = (Array.isArray(v) ? v : []) as Layer[];
      const upd = (n: Layer[]) => set(i, n);
      return (
        <div className="layers">
          {rows.map((L, k) => (
            <div key={k} className="layer">
              <input value={L.name} placeholder="Name on drawing" onChange={(e) => upd(rows.map((x, j) => (j === k ? { ...x, name: e.target.value } : x)))} />
              <select value={L.material} onChange={(e) => upd(rows.map((x, j) => (j === k ? { ...x, material: e.target.value } : x)))}>
                {MATERIALS.map((m) => <option key={m} value={m}>{m.replace(/_/g, " ")}</option>)}
              </select>
              <input className="num" type="number" value={L.thickness_mm} title="Thickness, mm"
                onChange={(e) => upd(rows.map((x, j) => (j === k ? { ...x, thickness_mm: Number(e.target.value) } : x)))} />
              <span className="muted">mm</span>
              {i.layer_flags.map((f) => (
                <label key={f} className="flag"><input type="checkbox" checked={!!(L as Record<string, unknown>)[f]}
                  onChange={(e) => upd(rows.map((x, j) => (j === k ? { ...x, [f]: e.target.checked } : x)))} />{f.replace(/_/g, " ")}</label>
              ))}
              <button className="iconbtn" title="Remove layer" onClick={() => upd(rows.filter((_, j) => j !== k))}>×</button>
            </div>
          ))}
          <button className="btn small" onClick={() => upd([...rows, { name: "", material: "concrete", thickness_mm: 100 }])}>+ Layer</button>
        </div>
      );
    }
    return (
      <input className={i.kind === "number" || i.kind === "integer" ? "num" : ""} type={i.kind === "number" || i.kind === "integer" ? "number" : "text"}
        value={show(v)} placeholder={i.kind === "list" ? "comma separated" : i.kind === "numbers" ? "e.g. 45, 200, 0+365" : ""} step="any"
        onChange={(e) => set(i, e.target.value)} />
    );
  }

  const missing = new Set(form?.missing);
  const unconfirmed = new Set(form?.unconfirmed);
  return (
    <section className="panel">
      <div className="ph">
        <div className="title">{form ? `${form.title}: inputs` : "Loading…"}</div>
        {form && <span className={`badge ${form.ready ? "approved" : "warning"}`}>{form.ready ? "ready" : `${form.missing.length + form.unconfirmed.length} to do`}</span>}
        <button className="iconbtn" title="Close" onClick={() => openDesign(null)}>×</button>
      </div>
      <div className="pbody">
        {err && <div className="error" style={{ marginBottom: 12, whiteSpace: "pre-wrap" }}>{err}</div>}
        {form && (
          <p className="muted" style={{ fontSize: 13, marginTop: 0 }}>
            Every value shows where it came from. Suggested values and values read from photos count only once you confirm them.
          </p>
        )}
        {groups.map(([g, items]) => (
          <div key={g} className="igroup">
            <h4>{g}</h4>
            {items.map((i) => {
              const rec = i.record;
              const need = missing.has(i.id) && !(i.id in draft);
              return (
                <div key={i.id} className={`irow ${need ? "need" : ""} ${unconfirmed.has(i.id) ? "unconf" : ""} ${i.tier === "default" ? "dflt" : ""}`}>
                  <div className="ilabel">
                    {i.label}{i.unit && !i.label.includes(i.unit) && <span className="muted"> ({i.unit})</span>}
                    {i.tier === "optional" && <span className="muted"> · optional</span>}
                  </div>
                  <div className="icontrol">
                    {control(i)}
                    {rec && !(i.id in draft) && (
                      <span className={`src ${rec.confirmed ? rec.source : "pending"} ${rec.source}`} title={rec.basis}>
                        {SOURCE[rec.source]}{rec.confirmed && (rec.source === "suggested" || rec.source === "photo") ? ", confirmed" : ""}{rec.basis ? `: ${rec.basis.replace(" (confirmed by the engineer)", "")}` : ""}
                      </span>
                    )}
                    {need && <span className="src need">Needed</span>}
                    {unconfirmed.has(i.id) && !(i.id in draft) && (
                      <button className="btn small primary" disabled={busy} onClick={() => save(draft, [i.id])}>Confirm</button>
                    )}
                  </div>
                  {i.suggestions && (!rec || rec.source !== "engineer") && (
                    <div className="sugs">
                      {Object.entries(i.suggestions).map(([k, x]) => (
                        <button key={k} className="sug" onClick={() => set(i, x)} title={i.suggestions_source}>{k}: {String(x)}</button>
                      ))}
                    </div>
                  )}
                  {i.help && <div className="ihelp">{i.help}</div>}
                </div>
              );
            })}
          </div>
        ))}
      </div>
      {form && (
        <div className="pfoot">
          {dirty ? (
            <>
              <button className="btn primary" disabled={busy} onClick={() => save(draft)}>Save changes</button>
              <button className="btn" disabled={busy} onClick={() => setDraft({})}>Discard</button>
            </>
          ) : (
            <button className="btn primary" disabled={busy || !form.ready} onClick={run}
              title={form.ready ? "Run the calculations and make a new version" : "Fill the needed inputs and confirm suggestions first"}>
              {busy ? "Working…" : "Run design"}
            </button>
          )}
          <span className="muted" style={{ fontSize: 12.5, marginLeft: "auto" }}>
            {form.ready ? "All inputs in place" : [form.missing.length && `${form.missing.length} needed`, form.unconfirmed.length && `${form.unconfirmed.length} to confirm`].filter(Boolean).join(" · ")}
          </span>
        </div>
      )}
    </section>
  );
}
