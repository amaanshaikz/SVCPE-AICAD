"use client";
import type { Design } from "@/lib/api";
import { useShell } from "./Shell";

export default function DesignCard({ d }: { d: Design }) {
  const { panel, openDesign } = useShell();
  const open = panel?.kind === "design" && panel.id === d.id;
  const { stop = 0, warning = 0 } = d.counts ?? {};
  return (
    <button className={`dcard ${open ? "open" : ""}`} onClick={() => openDesign(open ? null : d.id)}>
      <div className="thumb">⌗</div>
      <div style={{ minWidth: 0 }}>
        <div className="t">
          {d.title}
          <span className={`badge ${d.status}`}>v{d.version} · {d.status}</span>
          {stop > 0 && <span className="badge error">{stop} stop{stop > 1 ? "s" : ""}</span>}
          {!stop && warning > 0 && <span className="badge warning">{warning} warning{warning > 1 ? "s" : ""}</span>}
        </div>
        <div className="s">{d.summary}</div>
      </div>
    </button>
  );
}
