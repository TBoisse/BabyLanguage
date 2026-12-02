// Extraction: from a text, a YouTube link or a video picked on the phone, plus history.

import * as DocumentPicker from "expo-document-picker";
import { router, useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { FlatList, Platform, Pressable, StyleSheet, Text, View } from "react-native";

import { NoProfile } from "@/components/no-profile";
import { Button, Chip, Empty, ErrorText, Input, Screen, ui } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useSession } from "@/lib/session";
import { colors } from "@/lib/theme";
import type { Extraction } from "@/lib/types";

type Mode = "text" | "youtube" | "video";
const SOURCE_LABELS = { text: "Texte", youtube: "YouTube", video: "Vidéo" } as const;

export default function ExtractScreen() {
  const { profile, languages } = useSession();
  const [mode, setMode] = useState<Mode>("text");
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<Extraction[]>([]);
  // Multiple selection of the history (null = not selecting); deletion in two steps.
  const [selected, setSelected] = useState<Set<number> | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const loadHistory = useCallback(() => {
    if (profile) api<Extraction[]>(`/profiles/${profile.id}/extractions`).then(setHistory).catch(() => {});
  }, [profile]);
  useFocusEffect(loadHistory);

  if (!profile) return <Screen><NoProfile /></Screen>;

  const run = async (label: string, action: () => Promise<Extraction>) => {
    setBusy(label);
    setError(null);
    try {
      const extraction = await action();
      setTitle("");
      router.push(`/extraction/${extraction.id}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const extractText = () =>
    run("Extraction…", () =>
      api<Extraction>(`/profiles/${profile.id}/extractions/text`, { body: { text, title: title.trim() || null } }),
    );

  const extractYoutube = () =>
    run("Extraction…", () =>
      api<Extraction>(`/profiles/${profile.id}/extractions/youtube`, {
        body: { url: url.trim(), title: title.trim() || null },
      }),
    );

  const extractVideo = async () => {
    const picked = await DocumentPicker.getDocumentAsync({ type: ["video/*", "audio/*"], copyToCacheDirectory: true });
    if (picked.canceled) return;
    const asset = picked.assets[0];
    await run("Envoi…", async () => {
      // Already processed (same name, same size): open the result without uploading again.
      if (asset.size) {
        const params = new URLSearchParams({ name: asset.name, size: String(asset.size) });
        let existing: Extraction | null = null;
        try {
          existing = await api<Extraction>(`/profiles/${profile.id}/extractions/video?${params}`);
        } catch (e) {
          if (!(e instanceof ApiError && e.status === 404)) throw e;
        }
        if (existing) {
          return title.trim()
            ? api<Extraction>(`/extractions/${existing.id}`, { method: "PATCH", body: { title: title.trim() } })
            : existing;
        }
      }
      const form = new FormData();
      if (title.trim()) form.append("title", title.trim());
      if (Platform.OS === "web" && asset.file) {
        form.append("file", asset.file);
      } else {
        // React Native multipart file part.
        form.append("file", {
          uri: asset.uri,
          name: asset.name,
          type: asset.mimeType ?? "video/mp4",
        } as unknown as Blob);
      }
      return api<Extraction>(`/profiles/${profile.id}/extractions/video`, { form });
    });
  };

  const inProgress = (e: Extraction) => e.status === "pending" || e.status === "processing";
  const stopSelecting = () => {
    setSelected(null);
    setConfirmDelete(false);
  };
  const toggle = (e: Extraction) => {
    if (inProgress(e)) return;
    const next = new Set(selected ?? []);
    if (next.has(e.id)) next.delete(e.id);
    else next.add(e.id);
    setSelected(next);
    setConfirmDelete(false);
  };
  const deleteSelected = async () => {
    if (!selected?.size) return;
    if (!confirmDelete) {
      setConfirmDelete(true);
      return;
    }
    try {
      await api(`/profiles/${profile.id}/extractions/delete`, { body: { ids: [...selected] } });
      stopSelecting();
      loadHistory();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const header = (
    <View style={{ gap: 12, paddingVertical: 12 }}>
      <View style={styles.tabs}>
        {(Object.keys(SOURCE_LABELS) as Mode[]).map((m) => (
          <Chip key={m} label={SOURCE_LABELS[m]} active={mode === m} onPress={() => setMode(m)} />
        ))}
      </View>
      <Input value={title} onChangeText={setTitle} placeholder="Titre (facultatif)" maxLength={255} />
      {mode === "text" ? (
        <>
          <Input
            multiline
            value={text}
            onChangeText={setText}
            placeholder={`Coller un texte en ${languages[profile.source_lang]?.name.toLowerCase() ?? ""}`}
            style={{ minHeight: 160, textAlignVertical: "top" }}
          />
          <Button label={busy ?? "Extraire"} onPress={extractText} disabled={!!busy || !text.trim()} />
        </>
      ) : null}
      {mode === "youtube" ? (
        <>
          <Input
            value={url}
            onChangeText={setUrl}
            placeholder="https://www.youtube.com/watch?v=…"
            autoCapitalize="none"
            keyboardType="url"
          />
          <Text style={[ui.muted, { fontSize: 12 }]}>
            Sous-titres utilisés si disponibles, sinon transcription automatique.
          </Text>
          <Button label={busy ?? "Extraire"} onPress={extractYoutube} disabled={!!busy || !url.trim()} />
        </>
      ) : null}
      {mode === "video" ? (
        <Button label={busy ?? "Choisir une vidéo"} onPress={extractVideo} disabled={!!busy} />
      ) : null}
      <ErrorText text={error} />
      {history.length ? (
        <View style={styles.selectBar}>
          {selected ? (
            <>
              <Pressable onPress={stopSelecting} hitSlop={8}>
                <Text style={ui.muted}>Annuler</Text>
              </Pressable>
              <Pressable onPress={deleteSelected} disabled={!selected.size} hitSlop={8}>
                <Text style={{ color: confirmDelete ? colors.red : selected.size ? colors.text : colors.faint }}>
                  {confirmDelete
                    ? "Confirmer la suppression"
                    : selected.size
                      ? `Supprimer (${selected.size})`
                      : "Supprimer"}
                </Text>
              </Pressable>
            </>
          ) : (
            <Pressable onPress={() => setSelected(new Set())} hitSlop={8}>
              <Text style={ui.muted}>Sélectionner</Text>
            </Pressable>
          )}
        </View>
      ) : null}
    </View>
  );

  return (
    <Screen>
      <FlatList
        data={history}
        keyExtractor={(e) => String(e.id)}
        ListHeaderComponent={header}
        keyboardShouldPersistTaps="handled"
        renderItem={({ item }) => (
          <Pressable
            style={[styles.item, selected?.has(item.id) && styles.selected]}
            onPress={() => (selected ? toggle(item) : router.push(`/extraction/${item.id}`))}
            onLongPress={() => (selected ? toggle(item) : !inProgress(item) && setSelected(new Set([item.id])))}
          >
            {selected ? (
              <View style={[styles.check, selected.has(item.id) && styles.checked, inProgress(item) && { opacity: 0.3 }]} />
            ) : null}
            <Text style={styles.kind}>{SOURCE_LABELS[item.source_type]}</Text>
            <Text style={styles.title} numberOfLines={1}>
              {item.title}
            </Text>
            {item.status === "done" ? (
              <Text style={ui.muted}>{item.word_count}</Text>
            ) : item.status === "failed" ? (
              <Text style={{ color: colors.red, fontSize: 12 }}>Échec</Text>
            ) : (
              <Text style={{ color: colors.yellow, fontSize: 12 }}>En cours</Text>
            )}
          </Pressable>
        )}
        ListEmptyComponent={<Empty text="Aucune extraction." />}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  tabs: { flexDirection: "row", gap: 6 },
  item: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, paddingHorizontal: 4, borderRadius: 8 },
  selected: { backgroundColor: colors.surface },
  selectBar: { flexDirection: "row", justifyContent: "flex-end", gap: 20, paddingTop: 4 },
  check: { width: 18, height: 18, borderRadius: 4, borderWidth: 2, borderColor: colors.faint },
  checked: { backgroundColor: colors.accent, borderColor: colors.accent },
  kind: { width: 60, color: colors.faint, fontSize: 11, textTransform: "uppercase" },
  title: { flex: 1, color: colors.text },
});
