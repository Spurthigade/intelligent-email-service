import { useCallback, useEffect, useState } from "react";
import { fetchTopics, type Topic } from "../api/topics";

type TopicsState =
  | { status: "loading" }
  | { status: "error" }
  | { status: "loaded"; topics: Topic[] };

export function useTopics() {
  const [state, setState] = useState<TopicsState>({ status: "loading" });

  const reload = useCallback(async () => {
    try {
      setState({ status: "loaded", topics: await fetchTopics() });
    } catch {
      setState({ status: "error" });
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  return { state, reload };
}
