// Word row, "⋯" action menu and the hook that applies actions (same behaviour as the website).

import { useState } from "react";
import { Modal, Pressable, StyleSheet, Text, View } from "react-native";

import { api } from "@/lib/api";
import { colors, stateBackground, wordState } from "@/lib/theme";
import type { Word, WordAction } from "@/lib/types";
import { Icon } from "./icon";

export function WordRow({ word, onMenu }: { word: Word; onMenu: (word: Word) => void }) {
  const state = wordState(word);
  return (
    <View style={[styles.row, { backgroundColor: stateBackground[state] }, word.hidden && styles.hidden]}>
      <Text style={styles.rank}>{word.rank ?? ""}</Text>
      <View style={styles.word}>
        <Text style={styles.text}>{word.text}</Text>
        {word.reading ? <Text style={styles.reading}>{word.reading}</Text> : null}
      </View>
      <Text style={styles.translation} numberOfLines={1}>
        {word.translation ?? "—"}
      </Text>
      {word.in_source ? <Text style={styles.small}>×{word.in_source}</Text> : null}
      <Text style={styles.count}>{word.encounters}</Text>
      <Pressable hitSlop={10} onPress={() => onMenu(word)} accessibilityLabel="Actions">
        <Icon name="more" size={20} color={colors.muted} />
      </Pressable>
    </View>
  );
}

const ACTIONS: { action: WordAction; label: string; dot?: string }[] = [
  { action: "unknown", label: "Inconnu", dot: "transparent" },
  { action: "learning", label: "En apprentissage", dot: colors.yellow },
  { action: "known", label: "Appris", dot: colors.accent },
];

/** Bottom-sheet menu + optimistic update. `onChange` receives the word with its new state. */
export function useWordMenu(profileId: number | undefined, onChange: (word: Word) => void) {
  const [word, setWord] = useState<Word | null>(null);
  const [showInfo, setShowInfo] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const open = (target: Word, withInfo = false) => {
    setError(null);
    setShowInfo(withInfo);
    setWord(target);
  };

  const apply = async (action: WordAction) => {
    if (!word || !profileId) return;
    const previous = word;
    setWord(null);
    onChange({
      ...previous,
      status: ["unknown", "learning", "known"].includes(action) ? (action as Word["status"]) : previous.status,
      hidden: action === "hide" ? true : action === "show" ? false : previous.hidden,
    });
    try {
      const updated = await api<Word>(`/profiles/${profileId}/words/${previous.lemma_id}`, {
        method: "PATCH",
        body: { action },
      });
      onChange({ ...previous, ...updated, in_source: previous.in_source });
    } catch (e) {
      onChange(previous);
      setError((e as Error).message);
    }
  };

  const menu = (
    <Modal transparent visible={word !== null} animationType="fade" onRequestClose={() => setWord(null)}>
      <Pressable style={styles.backdrop} onPress={() => setWord(null)}>
        <Pressable style={styles.sheet}>
          {word && showInfo ? (
            <View style={styles.info}>
              <Text style={styles.text}>
                {word.text} <Text style={styles.reading}>{word.reading ?? ""}</Text>
              </Text>
              <Text style={styles.translationInfo}>{word.translation ?? "—"}</Text>
            </View>
          ) : null}
          {ACTIONS.map(({ action, label, dot }) => (
            <Pressable key={action} style={styles.item} onPress={() => apply(action)}>
              <View style={[styles.dot, { backgroundColor: dot }, action === "unknown" && styles.dotEmpty]} />
              <Text style={[styles.itemText, word?.status === action && { color: colors.accent }]}>{label}</Text>
            </Pressable>
          ))}
          <Pressable style={[styles.item, styles.separator]} onPress={() => apply(word?.hidden ? "show" : "hide")}>
            <Text style={[styles.itemText, { color: colors.muted }]}>{word?.hidden ? "Afficher" : "Masquer"}</Text>
          </Pressable>
        </Pressable>
      </Pressable>
    </Modal>
  );

  return { open, menu, error };
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: 10, paddingHorizontal: 10, paddingVertical: 10, borderRadius: 8 },
  hidden: { opacity: 0.4 },
  rank: { width: 38, textAlign: "right", fontSize: 11, color: colors.faint, fontVariant: ["tabular-nums"] },
  word: { flexShrink: 0 },
  text: { color: colors.text, fontSize: 16, fontWeight: "500" },
  reading: { color: colors.muted, fontSize: 11 },
  translation: { flex: 1, color: colors.muted, fontSize: 15 },
  small: { color: colors.faint, fontSize: 11 },
  count: { minWidth: 22, textAlign: "right", color: colors.muted, fontSize: 13, fontVariant: ["tabular-nums"] },
  backdrop: { flex: 1, justifyContent: "flex-end", backgroundColor: "rgba(0,0,0,0.5)" },
  sheet: { backgroundColor: colors.surface, borderTopLeftRadius: 16, borderTopRightRadius: 16, paddingBottom: 28, paddingTop: 8 },
  info: { paddingHorizontal: 20, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: colors.line },
  translationInfo: { color: colors.muted, marginTop: 2 },
  item: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 20, paddingVertical: 14 },
  itemText: { color: colors.text, fontSize: 16 },
  separator: { borderTopWidth: 1, borderTopColor: colors.line },
  dot: { width: 10, height: 10, borderRadius: 5 },
  dotEmpty: { borderWidth: 1, borderColor: colors.faint },
});
