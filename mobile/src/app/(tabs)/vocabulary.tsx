// Vocabulary: words of the source language by frequency, with search, state filters,
// infinite scroll and the "⋯" menu.

import { useFocusEffect } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { FlatList, ScrollView, StyleSheet, Text, View } from "react-native";

import { Icon } from "@/components/icon";
import { NoProfile } from "@/components/no-profile";
import { Chip, Empty, ErrorText, Input, Loading, Screen } from "@/components/ui";
import { useWordMenu, WordRow } from "@/components/word";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { colors } from "@/lib/theme";
import type { Coverage, Word } from "@/lib/types";

const PAGE = 100;
const FILTERS = [
  ["", "Tous"],
  ["unknown", "Inconnus"],
  ["seen", "Vus"],
  ["to_learn", "À apprendre"],
  ["learning", "En cours"],
  ["known", "Appris"],
] as const;

export default function VocabularyScreen() {
  const { profile } = useSession();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [words, setWords] = useState<Word[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [coverage, setCoverage] = useState<Coverage | null>(null);
  const done = useRef(false);
  const loadingMore = useRef(false);
  const request = useRef(0);

  const load = useCallback(
    async (reset: boolean) => {
      if (!profile || (!reset && (done.current || loadingMore.current))) return;
      loadingMore.current = true;
      const id = ++request.current;
      const offset = reset ? 0 : words.length;
      const params = new URLSearchParams({ offset: String(offset), limit: String(PAGE) });
      if (status) params.set("status", status);
      if (query.trim()) params.set("q", query.trim());
      try {
        const page = await api<Word[]>(`/profiles/${profile.id}/words?${params}`);
        if (id !== request.current) return; // a newer search started meanwhile
        done.current = page.length < PAGE;
        setWords((current) => (reset ? page : [...current, ...page]));
        setError(null);
      } catch (e) {
        setError((e as Error).message);
      } finally {
        loadingMore.current = false;
        setLoading(false);
      }
    },
    [profile, status, query, words.length],
  );

  // New search / filter / profile: reload from the top (search is debounced).
  useEffect(() => {
    done.current = false;
    const timer = setTimeout(() => load(true), query ? 350 : 0);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profile?.id, status, query]);

  const loadCoverage = useCallback(() => {
    if (profile) api<Coverage>(`/profiles/${profile.id}/coverage`).then(setCoverage).catch(() => {});
  }, [profile]);

  // Coming back to the tab: refresh states changed elsewhere (extraction, learning).
  useFocusEffect(
    useCallback(() => {
      loadCoverage();
      if (words.length) {
        done.current = false;
        load(true);
      }
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []),
  );

  const { open, menu, error: menuError } = useWordMenu(profile?.id, (updated) => {
    setWords((current) => current.map((w) => (w.lemma_id === updated.lemma_id ? updated : w)));
    loadCoverage();
  });

  if (!profile) return <Screen><NoProfile /></Screen>;

  return (
    <Screen>
      {coverage?.total ? <CoverageBar coverage={coverage} /> : null}
      <View style={styles.filters}>
        <View style={styles.search}>
          <View style={styles.searchIcon}>
            <Icon name="search" size={16} color={colors.faint} />
          </View>
          <Input placeholder="Rechercher" value={query} onChangeText={setQuery} autoCapitalize="none" style={{ paddingLeft: 34 }} />
        </View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
          {FILTERS.map(([value, label]) => (
            <Chip key={value} label={label} active={status === value} onPress={() => setStatus(value)} />
          ))}
        </ScrollView>
        <ErrorText text={error ?? menuError} />
      </View>
      {loading ? (
        <Loading />
      ) : (
        <FlatList
          data={words}
          keyExtractor={(w) => String(w.lemma_id)}
          renderItem={({ item }) => <WordRow word={item} onMenu={(w) => open(w)} />}
          ItemSeparatorComponent={() => <View style={{ height: 4 }} />}
          onEndReached={() => load(false)}
          onEndReachedThreshold={0.5}
          ListEmptyComponent={<Empty text="Aucun mot." />}
          contentContainerStyle={{ paddingBottom: 16 }}
        />
      )}
      {menu}
    </Screen>
  );
}

/** Share of seen / being learned / learned words among the most frequent ones. */
function CoverageBar({ coverage: c }: { coverage: Coverage }) {
  const percent = (n: number) => `${((100 * n) / c.total).toFixed(1).replace(".", ",")} %`;
  const segments: [number, string][] = [
    [c.seen, colors.red],
    [c.to_learn, colors.orange],
    [c.learning, colors.yellow],
    [c.known, colors.accent],
  ];
  return (
    <View style={styles.coverage} accessibilityLabel={`États des ${c.total} mots les plus fréquents`}>
      <View style={styles.coverageRow}>
        <Text style={[styles.coverageItem, { color: colors.red }]}>
          <Text style={styles.coverageValue}>{percent(c.seen)}</Text> vus
        </Text>
        <Text style={[styles.coverageItem, { color: colors.orange }]}>
          <Text style={styles.coverageValue}>{percent(c.to_learn + c.learning)}</Text> à apprendre + en cours
        </Text>
        <Text style={[styles.coverageItem, { color: colors.accent }]}>
          <Text style={styles.coverageValue}>{percent(c.known)}</Text> appris
        </Text>
      </View>
      <View style={styles.track}>
        {segments.map(([n, color]) =>
          n ? <View key={color} style={{ width: `${(100 * n) / c.total}%`, backgroundColor: color }} /> : null,
        )}
      </View>
      <Text style={styles.coverageNote}>{c.total} premiers mots</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  coverage: { paddingTop: 12, gap: 6 },
  coverageRow: { flexDirection: "row", flexWrap: "wrap", columnGap: 16, rowGap: 2, alignItems: "baseline" },
  coverageItem: { fontSize: 13 },
  coverageValue: { fontSize: 17, fontWeight: "600", fontVariant: ["tabular-nums"] },
  track: { flexDirection: "row", height: 6, borderRadius: 3, overflow: "hidden", backgroundColor: colors.line },
  coverageNote: { color: colors.faint, fontSize: 11, textAlign: "right" },
  filters: { gap: 8, paddingVertical: 12 },
  search: { justifyContent: "center" },
  searchIcon: { position: "absolute", left: 12, zIndex: 1 },
});
