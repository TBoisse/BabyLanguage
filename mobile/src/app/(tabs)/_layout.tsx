// Bottom bar: 5 icons on one line; the active icon is slightly bigger and shows its title.

import { Tabs } from "expo-router";
import { Text } from "react-native";

import { Icon, type IconName } from "@/components/icon";
import { colors } from "@/lib/theme";

const TABS: { name: string; icon: IconName; title: string }[] = [
  { name: "index", icon: "planning", title: "Planning" },
  { name: "extract", icon: "extract", title: "Extraire" },
  { name: "vocabulary", icon: "vocabulary", title: "Vocabulaire" },
  { name: "learn", icon: "learn", title: "Apprendre" },
  { name: "profile", icon: "profile", title: "Profil" },
];

export default function TabLayout() {
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.accent,
        tabBarInactiveTintColor: colors.faint,
        tabBarStyle: { backgroundColor: colors.primary, borderTopColor: colors.line, height: 64 },
        tabBarItemStyle: { justifyContent: "center", paddingTop: 6 },
        sceneStyle: { backgroundColor: colors.primary },
      }}
    >
      {TABS.map(({ name, icon, title }) => (
        <Tabs.Screen
          key={name}
          name={name}
          options={{
            title,
            tabBarAccessibilityLabel: title,
            tabBarIcon: ({ focused, color }) => <Icon name={icon} size={focused ? 28 : 24} color={String(color)} />,
            tabBarLabel: ({ focused, color }) =>
              focused ? <Text style={{ color, fontSize: 11, fontWeight: "500" }}>{title}</Text> : null,
          }}
        />
      ))}
    </Tabs>
  );
}
