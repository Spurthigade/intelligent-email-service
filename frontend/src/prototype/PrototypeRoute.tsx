// PROTOTYPE — three UI variants of the whole app on one page, switchable via ?variant=A|B|C|D.
import { useState } from "react";
import { useProtoStore } from "./store";
import { Toast } from "./shared";
import { PrototypeSwitcher } from "./PrototypeSwitcher";
import { VariantA, name as nameA } from "./VariantA";
import { VariantB, name as nameB } from "./VariantB";
import { VariantC, name as nameC } from "./VariantC";
import { VariantD, name as nameD } from "./VariantD";

const VARIANTS = { A: { C: VariantA, name: nameA }, B: { C: VariantB, name: nameB }, C: { C: VariantC, name: nameC }, D: { C: VariantD, name: nameD } };
type Key = keyof typeof VARIANTS;

export function PrototypeRoute() {
  const store = useProtoStore();
  const initial = new URLSearchParams(location.search).get("variant") as Key | null;
  const [variant, setVariant] = useState<Key>(initial && initial in VARIANTS ? initial : "D");
  const go = (k: Key) => {
    const p = new URLSearchParams(location.search);
    p.set("variant", k);
    history.replaceState(null, "", `?${p}`);
    setVariant(k);
  };
  const V = VARIANTS[variant].C;
  return (
    <>
      <V store={store} />
      <Toast msg={store.toast} />
      {import.meta.env.DEV && (
        <PrototypeSwitcher
          keys={Object.keys(VARIANTS) as Key[]}
          current={variant}
          label={`${variant} (${VARIANTS[variant].name})`}
          onChange={go}
          state={{ job: store.job, model: store.model, topics: store.topics, digests: store.digests.length,
            conversations: store.conversations.map((c) => `${c.id} ${c.topic}/${c.priority}${c.read ? " read" : ""}${c.trashed ? " TRASHED" : ""}`) }}
        />
      )}
    </>
  );
}
