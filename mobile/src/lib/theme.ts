import type { WordStatus } from "./types";

// Same palette as the website (frontend/app.css).
export const colors = {
  primary: "#0a0a0a",
  accent: "#22c55e",
  surface: "#141414",
  line: "#262626",
  text: "#f5f5f5",
  muted: "#a3a3a3",
  faint: "#737373",
  red: "#f87171",
  orange: "#f97316",
  yellow: "#facc15",
};

// Background of a word row / annotated word, depending on its state.
export const stateBackground: Record<WordStatus | "hidden", string> = {
  unknown: "transparent",
  seen: "rgba(239, 68, 68, 0.2)",
  to_learn: "rgba(249, 115, 22, 0.2)",
  learning: "rgba(250, 204, 21, 0.2)",
  known: "rgba(34, 197, 94, 0.2)",
  hidden: "rgba(115, 115, 115, 0.1)",
};

// Annotated text: single words in running text need stronger colours than the rows.
export const textBackground: Record<WordStatus | "hidden", string> = {
  unknown: "transparent",
  seen: "rgba(239, 68, 68, 0.45)",
  to_learn: "rgba(249, 115, 22, 0.45)",
  learning: "rgba(250, 204, 21, 0.4)",
  known: "rgba(34, 197, 94, 0.4)",
  hidden: "transparent",
};

export function wordState(word: { status: WordStatus; hidden: boolean }) {
  return word.hidden ? "hidden" : word.status;
}
