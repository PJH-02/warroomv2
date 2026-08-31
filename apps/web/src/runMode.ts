import type { DataMode, DebateMode } from "./contracts/index.js"

export function resolveDataMode(value: string | undefined): DataMode {
  return value === "live" ? "live" : "demo"
}

export function resolveDebateMode(value: string | undefined): DebateMode {
  return value === "llm" ? "llm" : "deterministic"
}

export function resolveLlmRolloutStage(value: string | undefined): "one_analyst" | "full" {
  return value === "one_analyst" ? "one_analyst" : "full"
}

export function getPrimaryAnalystRunConfigIssue(
  dataMode: DataMode,
  debateMode: DebateMode,
): string | null {
  if (dataMode === "live" && debateMode === "llm") return null

  if (dataMode !== "live" && debateMode !== "llm") {
    return "The primary analyst run now requires live data and llm debate mode. Update VITE_WARROOM_DATA_MODE=live and VITE_WARROOM_DEBATE_MODE=llm, or keep a separate legacy deterministic/demo path."
  }

  if (dataMode !== "live") {
    return "The primary analyst run now requires VITE_WARROOM_DATA_MODE=live because /api/analyst-runs does not support demo snapshots."
  }

  return "The primary analyst run now requires VITE_WARROOM_DEBATE_MODE=llm because /api/analyst-runs does not support deterministic debate mode."
}
