// Small shared UI pieces.

import type { ReactNode } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, type TextInputProps, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { colors } from "@/lib/theme";

export function Screen({ children }: { children: ReactNode }) {
  return (
    <SafeAreaView edges={["top"]} style={styles.screen}>
      {children}
    </SafeAreaView>
  );
}

export function Button({
  label,
  onPress,
  variant = "accent",
  disabled,
}: {
  label: string;
  onPress: () => void;
  variant?: "accent" | "ghost";
  disabled?: boolean;
}) {
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      style={({ pressed }) => [
        styles.button,
        variant === "accent" ? styles.accent : styles.ghost,
        (pressed || disabled) && { opacity: 0.6 },
      ]}
    >
      <Text style={[styles.buttonText, variant === "accent" && { color: colors.primary }]}>{label}</Text>
    </Pressable>
  );
}

export function Input(props: TextInputProps) {
  return <TextInput placeholderTextColor={colors.faint} {...props} style={[styles.input, props.style]} />;
}

export function Chip({ label, active, onPress }: { label: string; active: boolean; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} style={[styles.chip, active && { borderColor: colors.accent }]}>
      <Text style={{ color: active ? colors.accent : colors.muted }}>{label}</Text>
    </Pressable>
  );
}

export function Loading() {
  return (
    <View style={styles.center}>
      <ActivityIndicator color={colors.accent} />
    </View>
  );
}

export function Empty({ text }: { text: string }) {
  return <Text style={styles.empty}>{text}</Text>;
}

export function ErrorText({ text }: { text: string | null }) {
  return text ? <Text style={styles.error}>{text}</Text> : null;
}

export const ui = StyleSheet.create({
  card: { backgroundColor: colors.surface, borderColor: colors.line, borderWidth: 1, borderRadius: 12, padding: 16 },
  muted: { color: colors.muted },
  text: { color: colors.text },
  label: { color: colors.muted, fontSize: 13, marginBottom: 4 },
});

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.primary, paddingHorizontal: 16 },
  button: { borderRadius: 8, paddingHorizontal: 16, paddingVertical: 12, alignItems: "center", justifyContent: "center" },
  accent: { backgroundColor: colors.accent },
  ghost: { borderWidth: 1, borderColor: colors.line },
  buttonText: { color: colors.text, fontWeight: "600", fontSize: 15 },
  input: {
    backgroundColor: colors.surface,
    borderColor: colors.line,
    borderWidth: 1,
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
    color: colors.text,
    fontSize: 15,
  },
  chip: { borderWidth: 1, borderColor: colors.line, borderRadius: 8, paddingHorizontal: 12, paddingVertical: 8 },
  center: { flex: 1, alignItems: "center", justifyContent: "center" },
  empty: { color: colors.faint, textAlign: "center", paddingVertical: 40 },
  error: { color: colors.red, marginTop: 8 },
});
