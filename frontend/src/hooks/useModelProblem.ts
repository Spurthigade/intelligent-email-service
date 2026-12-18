import { useCallback, useEffect, useState } from "react";
import { fetchModelProblem } from "../api/settings";

/** Re-checked when the window gets focus, e.g. after downloading the model in a terminal. */
export function useModelProblem() {
  const [problem, setProblem] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setProblem(await fetchModelProblem());
    } catch {
      setProblem(null);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const onFocus = () => void refresh();
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [refresh]);

  return { problem, refresh };
}
