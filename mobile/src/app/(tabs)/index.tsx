// Planning: account summary, profile summary and the 4-week review agenda.

import { router, useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";

import { NoProfile } from "@/components/no-profile";
import { Button, ErrorText, Loading, Screen, ui } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { colors } from "@/lib/theme";
import type { Planning } from "@/lib/types";

const WEEKDAYS = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"];
const MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];

function parseDay(iso: string) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

export default function PlanningScreen() {
  const { account, profile, languages } = useSession();
  const [data, setData] = useState<Planning | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    if (!profile) return;
    try {
      setData(await api<Planning>(`/profiles/${profile.id}/planning?days=28`));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [profile]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

  if (!profile) return <Screen><NoProfile /></Screen>;
  if (!data) return <Screen>{error ? <ErrorText text={error} /> : <Loading />}</Screen>;

  const first = parseDay(data.agenda[0].day);
  const offset = (first.getDay() + 6) % 7; // Monday first
  const remaining = data.today.total - data.today.done;

  return (
    <Screen>
      <ScrollView
        contentContainerStyle={{ paddingVertical: 16, gap: 12 }}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            tintColor={colors.accent}
            onRefresh={async () => {
              setRefreshing(true);
              await load();
              setRefreshing(false);
            }}
          />
        }
      >
        <View style={[ui.card, styles.rowCard]}>
          <View style={styles.avatar}>
            <Text style={styles.avatarText}>{account?.display_name.slice(0, 1).toUpperCase()}</Text>
          </View>
          <View style={{ flex: 1 }}>
            <Text style={ui.text}>{account?.display_name}</Text>
            <Text style={[ui.muted, { fontSize: 13 }]}>
              {data.summary.profiles} profil{data.summary.profiles > 1 ? "s" : ""} · {data.summary.known} appris ·{" "}
              {data.summary.encountered} rencontrés
            </Text>
          </View>
        </View>

        <View style={[ui.card, styles.rowCard]}>
          <View style={{ flex: 1 }}>
            <Text style={ui.text}>
              {languages[profile.source_lang]?.name} <Text style={ui.muted}>→ {languages[profile.target_lang]?.name}</Text>
            </Text>
            <View style={styles.counts}>
              <Dot color="#ef4444" value={data.counts.seen} />
              <Dot color={colors.orange} value={data.counts.to_learn} />
              <Dot color={colors.yellow} value={data.counts.learning} />
              <Dot color={colors.accent} value={data.counts.known} />
            </View>
          </View>
          {remaining > 0 ? (
            <Button label={`${remaining} à réviser`} onPress={() => router.navigate("/learn")} />
          ) : data.today.total ? (
            <Text style={{ color: colors.accent }}>Terminé ✓</Text>
          ) : null}
        </View>

        <View style={styles.grid}>
          {WEEKDAYS.map((d) => (
            <Text key={d} style={styles.weekday}>
              {d}
            </Text>
          ))}
          {Array.from({ length: offset }, (_, i) => (
            <View key={`pad${i}`} style={styles.cell} />
          ))}
          {data.agenda.map((day, i) => {
            const date = parseDay(day.day);
            const isToday = i === 0;
            return (
              <View key={day.day} style={styles.cell}>
                <View
                  style={[
                    styles.day,
                    isToday && { borderColor: colors.accent },
                    day.due > 0 && { backgroundColor: colors.surface },
                  ]}
                >
                  <Text style={[styles.dayNumber, isToday && { color: colors.accent }]}>
                    {date.getDate()}
                    {date.getDate() === 1 || i === 0 ? ` ${MONTHS[date.getMonth()]}` : ""}
                  </Text>
                  {day.due > 0 ? <Text style={styles.due}>{day.due}</Text> : null}
                </View>
              </View>
            );
          })}
        </View>
        <Text style={[ui.muted, { fontSize: 12 }]}>Nombre de mots en cours à réviser par jour.</Text>
      </ScrollView>
    </Screen>
  );
}

function Dot({ color, value }: { color: string; value: number }) {
  return (
    <Text style={[ui.muted, { fontSize: 13 }]}>
      <Text style={{ color }}>● </Text>
      {value}
    </Text>
  );
}

const styles = StyleSheet.create({
  rowCard: { flexDirection: "row", alignItems: "center", gap: 12 },
  avatar: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: "rgba(34,197,94,0.15)",
    alignItems: "center",
    justifyContent: "center",
  },
  avatarText: { color: colors.accent, fontWeight: "600", fontSize: 16 },
  counts: { flexDirection: "row", gap: 12, marginTop: 4 },
  grid: { flexDirection: "row", flexWrap: "wrap", marginTop: 8 },
  weekday: { width: `${100 / 7}%`, textAlign: "center", color: colors.faint, fontSize: 12, paddingBottom: 6 },
  cell: { width: `${100 / 7}%`, aspectRatio: 1, padding: 2 },
  day: { flex: 1, borderWidth: 1, borderColor: colors.line, borderRadius: 8, alignItems: "center", justifyContent: "center" },
  dayNumber: { color: colors.faint, fontSize: 11 },
  due: { color: colors.text, fontWeight: "600", fontSize: 14, marginTop: 2 },
});
