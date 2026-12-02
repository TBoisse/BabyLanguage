// Shapes returned by the FastAPI JSON API (src/babylanguage/api/schemas.py).

export type WordStatus = "unknown" | "seen" | "to_learn" | "learning" | "known";
export type WordAction = "unknown" | "to_learn" | "known" | "hide" | "show";

export interface Word {
  lemma_id: number;
  text: string;
  reading: string | null;
  translation: string | null;
  status: WordStatus;
  hidden: boolean;
  encounters: number;
  rank: number | null;
  in_source: number | null;
}

export interface Account {
  id: number;
  email: string;
  display_name: string;
  timezone: string;
}

export interface Language {
  code: string;
  name: string;
  ideographic: boolean;
}

export interface Profile {
  id: number;
  source_lang: string;
  target_lang: string;
  daily_known: number;
  daily_learning: number;
}

export type ExtractionStatus = "pending" | "processing" | "done" | "failed";

export interface Extraction {
  id: number;
  source_type: "text" | "youtube" | "video";
  title: string; // displayed title: custom one, otherwise the first words of the text
  custom_title: string | null;
  status: ExtractionStatus;
  error: string | null;
  word_count: number;
  created_at: string;
  file_name: string | null;
  file_size: number | null;
}

export interface ExtractionDetail extends Extraction {
  words: Word[];
  segments: [string, number | null][] | null;
}

export interface StudyCard {
  item_id: number;
  word: Word;
  kind: "review" | "new";
}

export interface Study {
  day: string;
  done: number;
  total: number;
  card: StudyCard | null;
}

export interface Planning {
  today: Study;
  counts: Record<WordStatus, number>;
  agenda: { day: string; due: number }[];
  summary: { profiles: number; known: number; learning: number; encountered: number };
}

// States of the 1000 most frequent words (top of the vocabulary).
export interface Coverage {
  total: number;
  seen: number;
  to_learn: number;
  learning: number;
  known: number;
}
