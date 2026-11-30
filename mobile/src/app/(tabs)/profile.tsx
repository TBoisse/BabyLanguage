// Account, profile switching (stays on this tab), new profile, daily settings, sign out.

import { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { Button, Chip, ErrorText, Input, Screen, ui } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { colors } from "@/lib/theme";
import type { Profile } from "@/lib/types";

export default function ProfileScreen() {
  const { account, profiles, profile, languages, selectProfile, refresh, signOut } = useSession();
  const codes = Object.keys(languages);
  const [source, setSource] = useState<string | null>(null);
  const [target, setTarget] = useState("fr");
  const [error, setError] = useState<string | null>(null);

  const attempt = async (action: () => Promise<void>) => {
    setError(null);
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const create = () =>
    attempt(async () => {
      if (!source) return;
      const created = await api<Profile>("/profiles", { body: { source_lang: source, target_lang: target } });
      await refresh();
      await selectProfile(created.id);
      setSource(null);
    });

  const name = (code: string) => languages[code]?.name ?? code;

  return (
    <Screen>
      <ScrollView contentContainerStyle={{ gap: 16, paddingVertical: 16 }} keyboardShouldPersistTaps="handled">
        <View style={[ui.card, styles.account]}>
          <View style={{ flex: 1 }}>
            <Text style={ui.text}>{account?.display_name}</Text>
            <Text style={[ui.muted, { fontSize: 13 }]}>{account?.email}</Text>
          </View>
          <Pressable onPress={signOut} hitSlop={8}>
            <Text style={ui.muted}>Déconnexion</Text>
          </Pressable>
        </View>

        {profiles.length ? (
          <View style={{ gap: 4 }}>
            {profiles.map((p) => (
              <Pressable
                key={p.id}
                onPress={() => selectProfile(p.id)}
                style={[styles.profile, p.id === profile?.id && { backgroundColor: colors.surface }]}
              >
                <Text style={[ui.text, { flex: 1 }]}>
                  {name(p.source_lang)} <Text style={ui.muted}>→ {name(p.target_lang)}</Text>
                </Text>
                {p.id === profile?.id ? <Text style={{ color: colors.accent, fontSize: 12 }}>actif</Text> : null}
              </Pressable>
            ))}
          </View>
        ) : null}

        {profile ? <DailySettings key={"settings:" + profile.id} profile={profile} /> : null}

        <View style={[ui.card, { gap: 10 }]}>
          <Text style={ui.label}>{"J'apprends"}</Text>
          <View style={styles.chips}>
            {codes.map((code) => (
              <Chip key={code} label={name(code)} active={source === code} onPress={() => setSource(code)} />
            ))}
          </View>
          <Text style={ui.label}>Traduit en</Text>
          <View style={styles.chips}>
            {codes
              .filter((code) => code !== source)
              .map((code) => (
                <Chip key={code} label={name(code)} active={target === code} onPress={() => setTarget(code)} />
              ))}
          </View>
          <Button label="Ajouter" onPress={create} disabled={!source || source === target} />
        </View>
        <ErrorText text={error} />

        {profile ? (
          <DeleteProfile key={"delete:" + profile.id} profile={profile} label={`${name(profile.source_lang)} → ${name(profile.target_lang)}`} />
        ) : null}
      </ScrollView>
    </Screen>
  );
}

/** Daily n/m settings; keyed by profile so the form resets when switching profile. */
function DailySettings({ profile }: { profile: Profile }) {
  const { refresh } = useSession();
  const [dailyKnown, setDailyKnown] = useState(String(profile.daily_known));
  const [dailyLearning, setDailyLearning] = useState(String(profile.daily_learning));
  const [message, setMessage] = useState<string | null>(null);

  const save = async () => {
    try {
      await api(`/profiles/${profile.id}`, {
        method: "PATCH",
        body: { daily_known: Number(dailyKnown) || 0, daily_learning: Number(dailyLearning) || 0 },
      });
      await refresh();
      setMessage("Pris en compte à partir de la prochaine session.");
    } catch (e) {
      setMessage((e as Error).message);
    }
  };

  return (
    <View style={[ui.card, { gap: 12 }]}>
      <View style={{ flexDirection: "row", gap: 12 }}>
        <View style={{ flex: 1 }}>
          <Text style={ui.label}>Mots appris / jour</Text>
          <Input keyboardType="number-pad" value={dailyKnown} onChangeText={setDailyKnown} />
        </View>
        <View style={{ flex: 1 }}>
          <Text style={ui.label}>Mots en cours / jour</Text>
          <Input keyboardType="number-pad" value={dailyLearning} onChangeText={setDailyLearning} />
        </View>
      </View>
      <Button label="Enregistrer" variant="ghost" onPress={save} />
      {message ? <Text style={[ui.muted, { fontSize: 12 }]}>{message}</Text> : null}
    </View>
  );
}

/** Two-step deletion (no native confirm dialog); keyed by profile so it resets on switch. */
function DeleteProfile({ profile, label }: { profile: Profile; label: string }) {
  const { refresh } = useSession();
  const [confirm, setConfirm] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const remove = async () => {
    if (!confirm) {
      setConfirm(true);
      return;
    }
    try {
      await api(`/profiles/${profile.id}`, { method: "DELETE" });
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <Pressable onPress={remove} style={{ alignItems: "center" }}>
      <Text style={{ color: confirm ? colors.red : colors.faint }}>
        {confirm ? `Confirmer : supprimer ${label} et sa progression` : "Supprimer ce profil"}
      </Text>
      <ErrorText text={error} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  account: { flexDirection: "row", alignItems: "center", gap: 12 },
  profile: { flexDirection: "row", alignItems: "center", paddingHorizontal: 12, paddingVertical: 12, borderRadius: 8 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
});
