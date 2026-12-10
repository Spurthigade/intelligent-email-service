// PROTOTYPE — floating variant switcher. Dev builds only.
import { useEffect, useState } from "react";

export function PrototypeSwitcher<K extends string>({ keys, current, label, onChange, state }:
  { keys: K[]; current: K; label: string; onChange: (k: K) => void; state: unknown }) {
  const [showState, setShowState] = useState(false);
  const step = (d: number) => onChange(keys[(keys.indexOf(current) + d + keys.length) % keys.length]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (el.closest("input, textarea, select, [contenteditable]")) return;
      if (e.key === "ArrowLeft") step(-1);
      if (e.key === "ArrowRight") step(1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <div className="proto-switcher">
      {showState && <pre className="proto-state">{JSON.stringify(state, null, 2)}</pre>}
      <div className="proto-bar">
        <button onClick={() => step(-1)}>←</button>
        <span>{label}</span>
        <button onClick={() => step(1)}>→</button>
        <button onClick={() => setShowState((s) => !s)}>{showState ? "hide state" : "state"}</button>
      </div>
    </div>
  );
}
