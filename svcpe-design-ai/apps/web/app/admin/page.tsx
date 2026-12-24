"use client";
// Admins: people and their roles, and the audit log (who changed, ran, approved, uploaded or downloaded what).
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type U = { id: string; email: string; name: string; role: "viewer" | "engineer" | "admin"; created_at: string };
type A = { id: number; action: string; target_type: string | null; target_id: string | null; detail: Record<string, unknown>;
  created_at: string; email: string | null; name: string | null };

const ACTION: Record<string, string> = {
  "chat.create": "Started a chat", "chat.delete": "Deleted a chat", "chat.message": "Sent a message",
  "file.upload": "Uploaded a file", "file.download": "Downloaded a file", "inputs.update": "Changed inputs",
  "inputs.import": "Imported a table", "design.run": "Ran a design", "design.approve": "Approved a design",
  "user.role": "Changed a role",
};

export default function Admin() {
  const [users, setUsers] = useState<U[] | null>(null);
  const [log, setLog] = useState<A[]>([]);
  const [err, setErr] = useState("");
  const load = () => Promise.all([api<U[]>("/admin/users"), api<A[]>("/admin/audit?limit=200")])
    .then(([u, a]) => { setUsers(u); setLog(a); })
    .catch((e) => setErr(e instanceof Error ? e.message : String(e)));
  useEffect(() => { load(); }, []);

  async function setRole(u: U, role: string) {
    try {
      await api(`/admin/users/${u.id}`, { method: "PATCH", body: JSON.stringify({ role }) });
      await load();
    } catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
  }

  return (
    <div className="scroll">
      <div className="lib">
        <h1>Admin</h1>
        {err && <div className="check error">{err}</div>}
        <h3>People</h3>
        <table className="ctable">
          <thead><tr><th>Name</th><th>Email</th><th>Role</th></tr></thead>
          <tbody>
            {users?.map((u) => (
              <tr key={u.id}>
                <td>{u.name}</td><td>{u.email}</td>
                <td><select value={u.role} onChange={(e) => setRole(u, e.target.value)}>
                  <option value="viewer">viewer</option><option value="engineer">engineer</option><option value="admin">admin</option>
                </select></td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="muted" style={{ fontSize: 13 }}>Viewers read the library and issued files; engineers design and approve; admins also manage roles.</p>
        <h3>Audit log</h3>
        <table className="ctable">
          <thead><tr><th>When</th><th>Who</th><th>What</th><th>Details</th></tr></thead>
          <tbody>
            {log.map((a) => (
              <tr key={a.id}>
                <td>{new Date(a.created_at).toLocaleString()}</td>
                <td>{a.name || a.email || "Assistant"}</td>
                <td>{ACTION[a.action] ?? a.action}</td>
                <td className="muted">{Object.entries(a.detail).filter(([, v]) => v !== null && v !== "" && !(Array.isArray(v) && !v.length))
                  .map(([k, v]) => `${k.replace(/_/g, " ")}: ${Array.isArray(v) ? v.join(", ") : String(v)}`).join("; ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
