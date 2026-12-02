// Extraction result: word list (same rows as the vocabulary) and the colored annotated text.

import { router, useLocalSearchParams } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { FlatList, Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, View } from "react-native";

import { Chip, Empty, ErrorText, Loading, Screen, ui } from "@/components/ui";
import { useWordMenu, WordRow } from "@/components/word";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { colors, textBackground, wordState } from "@/lib/theme";
import type { ExtractionDetail, Word } from "@/lib/types";

export default function ExtractionScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { profile } = useSession();
  const [data, setData] = useState<ExtractionDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<"words" | "text">("words");
  const [title, setTitle] = useState<string | null>(null); // being edited; null = not loaded
  const [textColors, setTextColors] = useState(true); // always on when the screen opens

  // Load, then poll while a video is still being processed in the background.
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      try {
        const detail = await api<ExtractionDetail>(`/extractions/${id}`);
        if (cancelled) return;
        setData(detail);
        setTitle((current) => current ?? detail.custom_title ?? "");
        if (detail.status === "pending" || detail.status === "processing") timer = setTimeout(tick, 3000);
      } catch (e) {
        if (!cancelled) setError((e as Error).message);
      }
    };
    tick();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [id]);

  const updateWord = (updated: Word) =>
    setData((current) =>
      current && {
        ...current,
        words: current.words.map((w) =>
          w.lemma_id === updated.lemma_id ? { ...updated, in_source: w.in_source } : w,
        ),
      },
    );
  const { open, menu, error: menuError } = useWordMenu(profile?.id, updateWord);

  // Title editable at any time; emptied = default title (first words of the text).
  const saveTitle = async () => {
    if (!data || title === null || title.trim() === (data.custom_title ?? "")) return;
    try {
      const updated = await api<ExtractionDetail>(`/extractions/${id}`, {
        method: "PATCH",
        body: { title: title.trim() || null },
      });
      setData((current) => current && { ...current, title: updated.title, custom_title: updated.custom_title });
      setTitle(updated.custom_title ?? "");
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const byId = useMemo(() => new Map(data?.words.map((w) => [w.lemma_id, w]) ?? []), [data]);

  return (
    <Screen>
      <View style={styles.header}>
        <Pressable onPress={() => router.back()} hitSlop={12} accessibilityLabel="Retour">
          <Text style={styles.back}>←</Text>
        </Pressable>
        <TextInput
          style={styles.title}
          value={title ?? ""}
          onChangeText={setTitle}
          onEndEditing={saveTitle}
          placeholder={data?.title ?? ""}
          placeholderTextColor={colors.muted}
          maxLength={255}
          returnKeyType="done"
          accessibilityLabel="Titre"
        />
        {data?.status === "done" ? <Text style={ui.muted}>{data.word_count} mots</Text> : null}
      </View>
      <ErrorText text={error ?? menuError} />

      {!data ? (
        <Loading />
      ) : data.status === "failed" ? (
        <View style={ui.card}>
          <Text style={{ color: colors.red }}>{data.error}</Text>
        </View>
      ) : data.status !== "done" ? (
        <View style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: 12 }}>
          <Loading />
          <Text style={ui.muted}>Extraction en cours…</Text>
        </View>
      ) : (
        <>
          {data.segments ? (
            <View style={styles.tabs}>
              <Chip label="Mots" active={view === "words"} onPress={() => setView("words")} />
              <Chip label="Texte" active={view === "text"} onPress={() => setView("text")} />
            </View>
          ) : null}
          {view === "words" || !data.segments ? (
            <FlatList
              data={data.words}
              keyExtractor={(w) => String(w.lemma_id)}
              renderItem={({ item }) => <WordRow word={item} onMenu={(w) => open(w)} />}
              ItemSeparatorComponent={() => <View style={{ height: 4 }} />}
              ListEmptyComponent={<Empty text="Aucun mot retenu dans cette source." />}
            />
          ) : (
            <ScrollView contentContainerStyle={{ paddingBottom: 24 }}>
              <View style={styles.toggle}>
                <Text style={ui.muted}>Couleurs</Text>
                <Switch
                  value={textColors}
                  onValueChange={setTextColors}
                  trackColor={{ false: colors.line, true: colors.accent }}
                  thumbColor={colors.text}
                  accessibilityLabel="Couleurs"
                />
              </View>
              <Text style={styles.annotated}>
                {data.segments.map(([text, lemmaId], i) => {
                  const word = lemmaId !== null ? byId.get(lemmaId) : undefined;
                  if (!word) return text;
                  // A hidden word is not colored in the text.
                  const background = textColors ? textBackground[wordState(word)] : "transparent";
                  return (
                    <Text key={i} onPress={() => open(word, true)} style={{ backgroundColor: background }}>
                      {text}
                    </Text>
                  );
                })}
              </Text>
            </ScrollView>
          )}
        </>
      )}
      {menu}
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12 },
  back: { color: colors.muted, fontSize: 20 },
  title: { flex: 1, color: colors.text, fontSize: 13, paddingVertical: 4 },
  tabs: { flexDirection: "row", gap: 6, marginBottom: 12 },
  toggle: { flexDirection: "row", alignItems: "center", justifyContent: "flex-end", gap: 8, marginBottom: 8 },
  annotated: { color: colors.text, fontSize: 18, lineHeight: 34 },
});
