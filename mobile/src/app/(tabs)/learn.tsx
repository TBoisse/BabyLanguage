// Daily learning session: one card at a time, tap to reveal, then Encore / Difficile / Correct.

import { router, useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { NoProfile } from "@/components/no-profile";
import { Button, ErrorText, Loading, Screen, ui } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { colors } from "@/lib/theme";
import type { Study, WordStatus } from "@/lib/types";

type Rating = "again" | "hard" | "good";

const CARD_LABELS: Partial<Record<WordStatus, string>> = { to_learn: "À APPRENDRE", learning: "EN COURS" };

export default function LearnScreen() {
  const { profile } = useSession();
  const [study, setStudy] = useState<Study | null>(null);
  const [revealed, setRevealed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useFocusEffect(
    useCallback(() => {
      if (!profile) return;
      setRevealed(false);
      api<Study>(`/profiles/${profile.id}/study`)
        .then(setStudy)
        .catch((e) => setError((e as Error).message));
    }, [profile]),
  );

  if (!profile) return <Screen><NoProfile /></Screen>;
  if (!study) return <Screen>{error ? <ErrorText text={error} /> : <Loading />}</Screen>;

  const rate = async (rating: Rating) => {
    if (!study.card || busy) return;
    setBusy(true);
    try {
      setStudy(await api<Study>(`/profiles/${profile.id}/study/items/${study.card.item_id}`, { body: { rating } }));
      setRevealed(false);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
      setStudy(await api<Study>(`/profiles/${profile.id}/study`));
    } finally {
      setBusy(false);
    }
  };

  const card = study.card;
  const progress = study.total ? study.done / study.total : 0;

  return (
    <Screen>
      <View style={styles.progressTrack}>
        <View style={[styles.progressBar, { width: `${progress * 100}%` }]} />
      </View>
      {study.total ? (
        <Text style={styles.count}>
          {study.done} / {study.total}
        </Text>
      ) : null}
      <ErrorText text={error} />

      {card ? (
        <>
          <Pressable style={styles.card} onPress={() => setRevealed(true)}>
            {CARD_LABELS[card.word.status] ? <Text style={styles.kind}>{CARD_LABELS[card.word.status]}</Text> : null}
            <Text style={styles.word}>{card.word.text}</Text>
            {card.word.reading ? <Text style={styles.reading}>{card.word.reading}</Text> : null}
            <Text style={[styles.translation, !revealed && { opacity: 0 }]}>{card.word.translation ?? "—"}</Text>
          </Pressable>
          <View style={styles.actions}>
            {revealed ? (
              <View style={styles.ratings}>
                <RateButton label="Encore" color={colors.red} onPress={() => rate("again")} disabled={busy} />
                <RateButton label="Difficile" color={colors.yellow} onPress={() => rate("hard")} disabled={busy} />
                <View style={{ flex: 1 }}>
                  <Button label="Correct" onPress={() => rate("good")} disabled={busy} />
                </View>
              </View>
            ) : (
              <Button label="Afficher" variant="ghost" onPress={() => setRevealed(true)} />
            )}
          </View>
        </>
      ) : (
        <View style={styles.empty}>
          <Text style={ui.muted}>{study.total ? "Session du jour terminée." : "Rien à réviser aujourd'hui."}</Text>
          <Button label="Vocabulaire" variant="ghost" onPress={() => router.navigate("/vocabulary")} />
        </View>
      )}
    </Screen>
  );
}

function RateButton(props: { label: string; color: string; onPress: () => void; disabled: boolean }) {
  return (
    <Pressable
      onPress={props.onPress}
      disabled={props.disabled}
      style={({ pressed }) => [styles.rate, { borderColor: props.color + "66" }, pressed && { opacity: 0.6 }]}
    >
      <Text style={{ color: props.color, fontWeight: "600", fontSize: 15 }}>{props.label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  progressTrack: { height: 4, borderRadius: 2, backgroundColor: colors.line, marginTop: 12, overflow: "hidden" },
  progressBar: { height: 4, backgroundColor: colors.accent },
  count: { color: colors.faint, fontSize: 12, textAlign: "right", marginTop: 6 },
  card: { flex: 1, alignItems: "center", justifyContent: "center", gap: 8 },
  kind: { color: colors.faint, fontSize: 11, letterSpacing: 1 },
  word: { color: colors.text, fontSize: 48, fontWeight: "600", textAlign: "center" },
  reading: { color: colors.muted, fontSize: 18 },
  translation: { color: colors.accent, fontSize: 20, marginTop: 24, textAlign: "center" },
  actions: { paddingBottom: 16 },
  ratings: { flexDirection: "row", gap: 8 },
  rate: { flex: 1, borderWidth: 1, borderRadius: 8, paddingVertical: 12, alignItems: "center" },
  empty: { flex: 1, alignItems: "center", justifyContent: "center", gap: 16 },
});
