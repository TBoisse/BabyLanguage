import { useState } from "react";
import { KeyboardAvoidingView, Platform, Pressable, StyleSheet, Text, View } from "react-native";

import { Button, ErrorText, Input, Screen } from "@/components/ui";
import { API_URL } from "@/lib/api";
import { useSession } from "@/lib/session";
import { colors } from "@/lib/theme";

export default function Login() {
  const { signIn, register } = useSession();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      if (mode === "login") await signIn(email.trim(), password);
      else await register(name.trim(), email.trim(), password);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen>
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={styles.container}>
        <Text style={styles.brand}>BABYLANGUAGE</Text>
        <View style={styles.form}>
          {mode === "register" ? (
            <Input placeholder="Prénom" value={name} onChangeText={setName} autoComplete="given-name" />
          ) : null}
          <Input
            placeholder="E-mail"
            value={email}
            onChangeText={setEmail}
            autoCapitalize="none"
            keyboardType="email-address"
            autoComplete="email"
          />
          <Input placeholder="Mot de passe" value={password} onChangeText={setPassword} secureTextEntry />
          <ErrorText text={error} />
          <Button
            label={mode === "login" ? "Se connecter" : "Créer le compte"}
            onPress={submit}
            disabled={busy || !email || !password || (mode === "register" && !name)}
          />
        </View>
        <Pressable onPress={() => setMode(mode === "login" ? "register" : "login")}>
          <Text style={styles.switch}>{mode === "login" ? "Créer un compte" : "J'ai déjà un compte"}</Text>
        </Pressable>
        <Text style={styles.server}>{API_URL}</Text>
      </KeyboardAvoidingView>
    </Screen>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, justifyContent: "center", maxWidth: 380, width: "100%", alignSelf: "center" },
  brand: { color: colors.accent, textAlign: "center", letterSpacing: 4, fontWeight: "600", marginBottom: 32 },
  form: { gap: 12 },
  switch: { color: colors.muted, textAlign: "center", marginTop: 24 },
  server: { color: colors.line, textAlign: "center", marginTop: 32, fontSize: 11 },
});
