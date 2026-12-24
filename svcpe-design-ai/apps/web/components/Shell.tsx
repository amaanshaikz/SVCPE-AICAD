"use client";
// App frame: sidebar on the left, page in the middle, design panel on the right (like Claude's artifact panel).
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { api, type ChatSummary } from "@/lib/api";
import { authEnabled, supabase } from "@/lib/auth";
import Sidebar from "./Sidebar";
import DesignPanel from "./DesignPanel";
import InputsPanel from "./InputsPanel";

export type Panel = { kind: "design"; id: string } | { kind: "inputs"; chatId: string; type: string } | null;
type Ctx = {
  chats: ChatSummary[];
  refreshChats: () => Promise<void>;
  panel: Panel;
  openDesign: (id: string | null) => void;
  openInputs: (chatId: string, type: string) => void;
  tick: number;                       // bumped when a design changes, so views reload
  changed: () => void;
};
const ShellCtx = createContext<Ctx>(null as unknown as Ctx);
export const useShell = () => useContext(ShellCtx);

export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const [ready, setReady] = useState(!authEnabled);
  const [chats, setChats] = useState<ChatSummary[]>([]);
  const [panel, setPanel] = useState<Panel>(null);
  const [tick, setTick] = useState(0);
  const isLogin = path === "/login";

  useEffect(() => {
    if (!supabase) return;
    supabase.auth.getSession().then(({ data }) => {
      if (!data.session && !isLogin) router.replace("/login");
      else setReady(true);
    });
    const { data } = supabase.auth.onAuthStateChange((_e, s) => { if (!s && !isLogin) router.replace("/login"); });
    return () => data.subscription.unsubscribe();
  }, [isLogin, router]);

  const refreshChats = useCallback(async () => { setChats(await api<ChatSummary[]>("/chats")); }, []);
  useEffect(() => { if (ready && !isLogin) refreshChats().catch(() => {}); }, [ready, isLogin, refreshChats]);
  useEffect(() => { setPanel(null); }, [path]);

  if (isLogin) return <>{children}</>;
  if (!ready) return null;
  return (
    <ShellCtx.Provider value={{
      chats, refreshChats, panel, tick, changed: () => setTick((t) => t + 1),
      openDesign: (id) => setPanel(id ? { kind: "design", id } : null),
      openInputs: (chatId, type) => setPanel({ kind: "inputs", chatId, type }),
    }}>
      <div className={`shell ${panel ? "with-panel" : ""}`}>
        <Sidebar />
        <main className="main">{children}</main>
        {panel?.kind === "design" && <DesignPanel id={panel.id} />}
        {panel?.kind === "inputs" && <InputsPanel chatId={panel.chatId} type={panel.type} />}
      </div>
    </ShellCtx.Provider>
  );
}
