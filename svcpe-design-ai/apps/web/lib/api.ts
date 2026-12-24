"use client";
import { accessToken } from "./auth";

export type Level = "stop" | "warning" | "note";
export type Flag = { id: string; layer: "universal" | "profile"; level: Level; message: string; source: string; profile?: string | null };
export type Qty = { item: string; nos: number; length_m: number | null; breadth_m: number | null; depth_m: number | null; qty: number; unit: string; note: string };
export type GenFile = { id: string; chat_id: string | null; design_id: string | null; kind: string; filename: string; size: number; created_at: string };
export type Layer = { name: string; material: string; thickness_mm: number; extra_width_m?: number; between_cutoffs?: boolean; widening_only?: boolean };
export type Source = "engineer" | "file" | "photo" | "suggested" | "default" | "drafted";
export type InputRecord = { id: string; label: string; unit: string; value: unknown; source: Source; basis: string; text?: string };
export type CalcStep = { title: string; formula: string; working: string; result: string; ref: string; table?: string[][] | null };
export type Column = { id: string; label: string; kind: "number" | "chainage" | "text"; unit: string; required: boolean; min: number | null; max: number | null; choices?: string[] | null };
export type Design = {
  id: string; chat_id: string; version: number; design_type: string; type_title: string; level: "engineered" | "drafted";
  template_id: string; title: string; summary: string; rationale: string; refs: string[]; quantities: Qty[];
  inputs: InputRecord[]; calc: CalcStep[]; results_table: [string, string][]; flags: Flag[]; reasons: Record<string, string>;
  counts: Record<Level, number>; status: "draft" | "approved" | "superseded"; created_by: "ai" | "engineer";
  approved_at: string | null; created_at: string; tool_use_id: string | null; engine_version: string | null; files?: GenFile[];
  sheets: string[];
};
export type InputSpec = {
  id: string; label: string; group: string; kind: "number" | "integer" | "text" | "choice" | "bool" | "layers" | "list" | "numbers" | "table" | "drawing";
  tier: "required" | "suggested" | "default" | "optional"; unit: string; help: string; choices: string[] | null;
  min: number | null; max: number | null; default: unknown; suggestions: Record<string, unknown> | null; suggestions_source: string;
  layer_flags: string[]; active: boolean; columns: Column[]; min_rows: number;
  record: { value: unknown; source: Source; basis: string; confirmed: boolean } | null;
};
export type InputsForm = { design_type: string; title: string; level: string; inputs: InputSpec[]; missing: string[]; unconfirmed: string[]; ready: boolean };
export type InputsSummary = { design_type: string; title: string; ready: boolean; missing: number; unconfirmed: number };
export type Attachment = { id: string; kind: string; filename: string; mime: string; size?: number };
export type Block = { type: "text"; text: string } | { type: "thinking"; text: string } | { type: "tool"; id: string; name: string; design_type?: string | null; done?: boolean; error?: boolean };
export type Item =
  | { type: "user"; id: string | number; text: string; attachments: Attachment[] }
  | { type: "assistant"; id: string | number; blocks: Block[] }
  | { type: "event"; id: string | number; text: string; design_id?: string };
export type ChatSummary = { id: string; title: string; updated_at: string };
export type ChatData = { chat: ChatSummary; items: Item[]; designs: Design[]; files: GenFile[]; running: boolean; inputs: InputsSummary[] };
export type LibraryGroup = {
  design_id: string; chat_id: string | null; title: string; version: number; summary: string; template_id: string;
  chat_title: string | null; created_at: string; files: GenFile[];
};
export type StreamEvent =
  | { type: "block_start"; kind: "text" | "thinking" }
  | { type: "text"; text: string }
  | { type: "thinking"; text: string }
  | { type: "tool_start"; id: string; name: string }
  | { type: "tool_done"; id: string; name: string; is_error: boolean; design_type?: string | null }
  | { type: "design"; design: Design }
  | { type: "inputs"; tool_use_id: string | null; design_type: string; status: { ready: boolean; missing: number; unconfirmed: number } }
  | { type: "error"; message: string }
  | { type: "done" };

async function headers(extra: Record<string, string> = {}): Promise<Record<string, string>> {
  const t = await accessToken();
  return { ...extra, ...(t ? { Authorization: `Bearer ${t}` } : {}) };
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function check(r: Response): Promise<Response> {
  if (r.ok) return r;
  let msg = r.statusText;
  try {
    const j = await r.json();
    msg = typeof j.detail === "string" ? j.detail : Array.isArray(j.detail) ? j.detail.map((d: { loc: string[]; msg: string }) => `${d.loc.join(".")}: ${d.msg}`).join("\n") : msg;
  } catch { /* not JSON */ }
  throw new ApiError(r.status, msg);
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const isJson = init.body && !(init.body instanceof FormData);
  const r = await fetch(`/api${path}`, { ...init, headers: await headers(isJson ? { "Content-Type": "application/json" } : {}) });
  return (await check(r)).json();
}

export const post = <T,>(path: string, body: unknown = {}) => api<T>(path, { method: "POST", body: JSON.stringify(body) });
export const put = <T,>(path: string, body: unknown = {}) => api<T>(path, { method: "PUT", body: JSON.stringify(body) });

/** Fetch a protected file as an object URL (img/iframe tags cannot send the auth header). */
export async function blobUrl(path: string): Promise<string> {
  const r = await check(await fetch(`/api${path}`, { headers: await headers() }));
  return URL.createObjectURL(await r.blob());
}

export async function download(f: GenFile) {
  const url = await blobUrl(`/files/${f.id}`);
  const a = document.createElement("a");
  a.href = url;
  a.download = f.filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

export async function upload(file: File, chatId?: string): Promise<Attachment> {
  const fd = new FormData();
  fd.append("file", file);
  if (chatId) fd.append("chat_id", chatId);
  return api<Attachment>("/uploads", { method: "POST", body: fd });
}

/** Fill a table input (survey levels) from a CSV / TXT / Excel file. */
export async function importTable<T>(chatId: string, type: string, inputId: string, file: File, offset?: number): Promise<T> {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("input_id", inputId);
  if (offset !== undefined) fd.append("offset_m", String(offset));
  return api<T>(`/chats/${chatId}/inputs/${type}/import`, { method: "POST", body: fd });
}

/** Send a message and read the server-sent events of the reply. */
export async function sendMessage(chatId: string, text: string, attachmentIds: string[], onEvent: (e: StreamEvent) => void, signal?: AbortSignal) {
  const r = await check(await fetch(`/api/chats/${chatId}/messages`, {
    method: "POST", signal, body: JSON.stringify({ text, attachment_ids: attachmentIds }),
    headers: await headers({ "Content-Type": "application/json" }),
  }));
  const reader = r.body!.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const chunk = buf.slice(0, i);
      buf = buf.slice(i + 2);
      if (chunk.startsWith("data: ")) onEvent(JSON.parse(chunk.slice(6)));
    }
  }
}

export const fmtSize = (n: number) => (n > 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`);
