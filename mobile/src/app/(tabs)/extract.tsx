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

  useFocusEffect(
    useCallback(() => {
      if (profile) api<Extraction[]>(`/profiles/${profile.id}/extractions`).then(setHistory).catch(() => {});
    }, [profile]),
  );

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
          <Pressable style={styles.item} onPress={() => router.push(`/extraction/${item.id}`)}>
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
  item: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, paddingHorizontal: 4 },
  kind: { width: 60, color: colors.faint, fontSize: 11, textTransform: "uppercase" },
  title: { flex: 1, color: colors.text },
});
