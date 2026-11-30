import { router } from "expo-router";
import { View } from "react-native";

import { Button, Empty } from "./ui";

/** Shown by every tab until the account has a profile. */
export function NoProfile() {
  return (
    <View style={{ flex: 1, justifyContent: "center", gap: 8 }}>
      <Empty text="Aucun profil." />
      <Button label="Créer un profil" onPress={() => router.navigate("/profile")} />
    </View>
  );
}
