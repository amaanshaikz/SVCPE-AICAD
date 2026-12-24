"use client";
// A conversation: messages, streamed replies, design cards, and the composer. Also the "new chat" screen.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, post, sendMessage, upload, type Attachment, type Block, type ChatData, type ChatSummary, type Design, type InputsSummary, type Item, type StreamEvent } from "@/lib/api";
import DesignCard from "./DesignCard";
import Markdown from "./Markdown";
import { useShell } from "./Shell";

const SETS = new Set(["set_inputs", "import_table_from_file", "draft_drawing"]);   // tools that change a chat's inputs
const TOOL_LABEL: Record<string, [string, string]> = {
  get_design_spec: ["Reading what the design needs", "Read what the design needs"],
  set_inputs: ["Recording inputs", "Recorded inputs"],
  import_table_from_file: ["Reading the levels file", "Imported levels from the file"],
  run_design: ["Calculating and drawing", "Ran the design"],
  try_layout: ["Trying a room layout", "Tried a room layout"],
  draft_drawing: ["Drafting the drawing", "Drafted the drawing"],
  search_similar_designs: ["Searching past designs", "Searched past designs"],
  get_design_record: ["Reading a past design", "Read a past design"],
};
const STARTERS = [
  "Storm-water drain along a 250 m ward street, about 2 ha draining to it, 3 road crossings",
  "Drain from the attached levels survey, outfall into the nallah at Ch 0",
  "CC road 4 m wide, 320 m long, internal ward road in a municipality",
  "BT road widening from 3.75 m to 7.5 m, 500 m, with gravel shoulders",
  "CC road 5.5 m with covered drains on both sides, 250 m",
  "CC road overlay on the existing road from the attached levels, keep it under the house plinths",
  "G+1 house on a 30 x 50 ft plot facing east: 2 bedrooms each floor, hall, kitchen, 2 toilets",
];

export default function ChatView({ chatId: initialId }: { chatId?: string }) {
  const { refreshChats, openDesign, openInputs, tick } = useShell();
  const [chatId, setChatId] = useState<string | undefined>(initialId);
  const [items, setItems] = useState<Item[]>([]);
  const [designs, setDesigns] = useState<Design[]>([]);
  const [inputs, setInputs] = useState<InputsSummary[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [atts, setAtts] = useState<Attachment[]>([]);
  const [uploading, setUploading] = useState(0);
  const scroller = useRef<HTMLDivElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const streamingRef = useRef(false);

  const load = useCallback(async (id: string) => {
    const d = await api<ChatData>(`/chats/${id}`);
    setItems(d.items);
    setDesigns(d.designs);
    setInputs(d.inputs);
  }, []);

  useEffect(() => { if (initialId) load(initialId).catch((e) => setError(e.message)); }, [initialId, load]);
  useEffect(() => { if (chatId && !streamingRef.current && tick) load(chatId).catch(() => {}); }, [tick, chatId, load]);
  useEffect(() => { scroller.current?.scrollTo({ top: scroller.current.scrollHeight }); }, [items]);

  async function addFiles(files: FileList | File[]) {
    for (const f of Array.from(files)) {
      setUploading((n) => n + 1);
      try { const a = await upload(f, chatId); setAtts((x) => [...x, a]); }
      catch (e) { setError(`${f.name}: ${(e as Error).message}`); }
      setUploading((n) => n - 1);
    }
  }

  function applyEvent(e: StreamEvent) {
    if (e.type === "design") {
      setDesigns((ds) => [...ds, e.design]);
      openDesign(e.design.id);
      return;
    }
    if (e.type === "inputs") {
      setInputs((xs) => {
        const t = { design_type: e.design_type, title: xs.find((x) => x.design_type === e.design_type)?.title ?? e.design_type, ...e.status };
        return xs.some((x) => x.design_type === e.design_type) ? xs.map((x) => (x.design_type === e.design_type ? t : x)) : [...xs, t];
      });
      return;
    }
    if (e.type === "error") { setError(e.message); return; }
    if (e.type === "done") return;
    setItems((its) => {
      const last = its[its.length - 1];
      if (!last || last.type !== "assistant") return its;
      const blocks: Block[] = [...last.blocks];
      const tail = blocks[blocks.length - 1];
      if (e.type === "block_start") blocks.push({ type: e.kind, text: "" });
      else if ((e.type === "text" || e.type === "thinking") && tail && tail.type === e.type) blocks[blocks.length - 1] = { ...tail, text: tail.text + e.text };
      else if (e.type === "text" || e.type === "thinking") blocks.push({ type: e.type, text: e.text });
      else if (e.type === "tool_start") blocks.push({ type: "tool", id: e.id, name: e.name });
      else if (e.type === "tool_done") {
        const i = blocks.findIndex((b) => b.type === "tool" && b.id === e.id);
        if (i >= 0) blocks[i] = { ...(blocks[i] as Extract<Block, { type: "tool" }>), done: true, error: e.is_error, design_type: e.design_type };
      }
      return [...its.slice(0, -1), { ...last, blocks }];
    });
  }

  async function send(text = input) {
    text = text.trim();
    if (!text || streaming || uploading) return;
    setError(null);
    let id = chatId;
    if (!id) {
      id = (await post<ChatSummary>("/chats")).id;
      setChatId(id);
      window.history.replaceState(null, "", `/c/${id}`);
    }
    const sent = atts;
    setInput(""); setAtts([]);
    setItems((its) => [...its, { type: "user", id: `u${Date.now()}`, text, attachments: sent }, { type: "assistant", id: `a${Date.now()}`, blocks: [] }]);
    setStreaming(true); streamingRef.current = true;
    refreshChats().catch(() => {});
    try { await sendMessage(id, text, sent.map((a) => a.id), applyEvent); }
    catch (e) { setError((e as Error).message); }
    streamingRef.current = false; setStreaming(false);
    await Promise.all([load(id).catch(() => {}), refreshChats().catch(() => {})]);
  }

  const byTool = new Map(designs.filter((d) => d.tool_use_id).map((d) => [d.tool_use_id!, d]));
  const byId = new Map(designs.map((d) => [d.id, d]));
  const inputsOf = new Map(inputs.map((x) => [x.design_type, x]));
  const shownCard = new Set<string>();   // an engineer-run design's card shows once, at the event that made it
  // the inputs card goes after the last set_inputs of each type, so the thread shows the current state once
  const lastSet = new Map<string, string>();
  for (const it of items) if (it.type === "assistant") for (const b of it.blocks) if (b.type === "tool" && SETS.has(b.name) && b.design_type) lastSet.set(b.design_type, b.id);
  const empty = items.length === 0 && !initialId;

  const composer = (
    <div className="composer-wrap">
      {chatId && inputs.length > 0 && (
        <div className="ibar">
          {inputs.map((x) => (
            <button key={x.design_type} onClick={() => openInputs(chatId, x.design_type)}>
              {x.title} inputs · {x.ready ? "ready" : [x.missing && `${x.missing} needed`, x.unconfirmed && `${x.unconfirmed} to confirm`].filter(Boolean).join(", ")}
            </button>
          ))}
        </div>
      )}
      <div className="composer" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); addFiles(e.dataTransfer.files); }}>
        {(atts.length > 0 || uploading > 0) && (
          <div className="row" style={{ flexWrap: "wrap", marginBottom: 6 }}>
            {atts.map((a) => (
              <span key={a.id} className="chip"><span>{a.kind === "image" ? "🖼" : a.kind === "document" ? "📄" : "📐"} {a.filename}</span>
                <button onClick={() => setAtts((x) => x.filter((y) => y.id !== a.id))}>×</button></span>
            ))}
            {uploading > 0 && <span className="chip"><span className="spin" /> Uploading…</span>}
          </div>
        )}
        <textarea
          rows={empty ? 3 : 1} value={input} placeholder={empty ? "Describe the work: road or drain, width, length, location…" : "Reply…"}
          onChange={(e) => { setInput(e.target.value); e.target.style.height = "auto"; e.target.style.height = `${e.target.scrollHeight}px`; }}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }}
          onPaste={(e) => { if (e.clipboardData.files.length) { e.preventDefault(); addFiles(e.clipboardData.files); } }}
        />
        <div className="row">
          <button className="iconbtn" title="Attach photos, sketches, PDFs or survey files" onClick={() => fileInput.current?.click()}>＋</button>
          <input ref={fileInput} type="file" multiple hidden accept="image/*,.pdf,.csv,.tsv,.txt,.xlsx,.xlsm,.kml,.geojson,.json,.dxf,.xyz,.asc"
            onChange={(e) => { if (e.target.files) addFiles(e.target.files); e.target.value = ""; }} />
          <button className="send" disabled={!input.trim() || streaming || uploading > 0} onClick={() => send()} title="Send">↑</button>
        </div>
      </div>
      <div className="hint">Designs are drafts until an engineer approves them. Check every drawing before issue.</div>
    </div>
  );

  if (empty) {
    return (
      <div className="hello">
        <h1><span className="star">✳</span> What are we designing today?</h1>
        {composer}
        <div className="starters">{STARTERS.map((s) => <button key={s} onClick={() => send(s)}>{s}</button>)}</div>
        {error && <div className="error" style={{ maxWidth: 760, margin: "12px auto" }}>{error}</div>}
      </div>
    );
  }

  return (
    <>
      <div className="scroll" ref={scroller}>
        <div className="thread">
          {items.map((it, idx) => {
            if (it.type === "user") return (
              <div key={it.id} className="msg-user">
                {it.attachments?.length > 0 && <div className="atts">{it.attachments.map((a) => <span key={a.id} className="chip"><span>{a.filename}</span></span>)}</div>}
                {it.text}
              </div>
            );
            if (it.type === "event") {
              const d = it.design_id ? byId.get(it.design_id) : undefined;
              return (
                <div key={it.id} style={{ display: "flex", flexDirection: "column" }}>
                  <div className="event">{it.text}</div>
                  {d && d.created_by === "engineer" && !shownCard.has(d.id) && shownCard.add(d.id) && <DesignCard d={d} />}
                </div>
              );
            }
            const live = streaming && idx === items.length - 1;
            return (
              <div key={it.id} className="msg-ai">
                {it.blocks.map((b, i) => {
                  if (b.type === "thinking") return b.text ? (
                    <details key={i} className="thinking" open={live && i === it.blocks.length - 1}>
                      <summary>{live && i === it.blocks.length - 1 ? "Thinking…" : "Thought process"}</summary><div>{b.text}</div>
                    </details>) : null;
                  if (b.type === "text") return <div key={i} className={live && i === it.blocks.length - 1 ? "cursor" : ""}><Markdown text={b.text} /></div>;
                  const d = byTool.get(b.id);
                  if (d) return <DesignCard key={i} d={d} />;
                  const done = b.done || !live;
                  const [doing, did] = TOOL_LABEL[b.name] ?? [b.name, b.name];
                  const chip = <span className={`tool ${b.error ? "err" : ""}`}>{done ? (b.error ? "⚠" : "✓") : <span className="spin" />}{done ? did : doing}{b.error ? " (see reply)" : ""}</span>;
                  const st = SETS.has(b.name) && b.design_type && lastSet.get(b.design_type) === b.id ? inputsOf.get(b.design_type) : undefined;
                  if (st && chatId) return (
                    <div key={i}>
                      {chip}
                      <button className="icard" onClick={() => openInputs(chatId, st.design_type)}>
                        <div className="t">{st.title}: inputs</div>
                        <div className="s">
                          {st.ready ? "All inputs in place. Ready to run." : [st.missing && `${st.missing} needed`, st.unconfirmed && `${st.unconfirmed} to confirm`].filter(Boolean).join(" · ")}
                          <span className="go">Open inputs →</span>
                        </div>
                      </button>
                    </div>
                  );
                  return <div key={i}>{chip}</div>;
                })}
                {live && it.blocks.length === 0 && <span className="tool"><span className="spin" />Working…</span>}
              </div>
            );
          })}
          {error && <div className="error">{error}</div>}
        </div>
      </div>
      {composer}
    </>
  );
}
