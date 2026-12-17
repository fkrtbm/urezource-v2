import React from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, TextInputProps, View, ViewStyle } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { colors, radius } from "@/theme";

export function Screen({ children, scroll = false, style }: { children: React.ReactNode; scroll?: boolean; style?: ViewStyle }) {
  return (
    <SafeAreaView style={[s.screen, style]}>
      {scroll ? (
        <ScrollView contentContainerStyle={s.scrollContent} keyboardShouldPersistTaps="handled">{children}</ScrollView>
      ) : (
        <View style={s.fill}>{children}</View>
      )}
    </SafeAreaView>
  );
}

export function Brand() {
  return (
    <Text style={s.brand}>
      <Text style={{ color: colors.brand }}>uR</Text>ezource
    </Text>
  );
}

export const H1 = ({ children }: { children: React.ReactNode }) => <Text style={s.h1}>{children}</Text>;
export const P = ({ children, muted, style }: { children: React.ReactNode; muted?: boolean; style?: object }) => (
  <Text style={[s.p, muted && { color: colors.muted }, style]}>{children}</Text>
);
export const ErrorText = ({ children }: { children?: string }) => (children ? <Text style={s.error}>{children}</Text> : null);

export function Button({ title, onPress, loading, disabled, variant = "primary" }: {
  title: string; onPress: () => void; loading?: boolean; disabled?: boolean; variant?: "primary" | "ghost" | "danger";
}) {
  const bg = variant === "primary" ? colors.accent : variant === "danger" ? colors.danger : "transparent";
  const fg = variant === "primary" ? colors.onAccent : variant === "danger" ? "#fff" : colors.text;
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled || loading}
      style={({ pressed }) => [s.btn, { backgroundColor: bg, opacity: disabled ? 0.45 : pressed ? 0.8 : 1 },
        variant === "ghost" && { borderWidth: 1, borderColor: colors.border }]}
    >
      {loading ? <ActivityIndicator color={fg} /> : <Text style={[s.btnText, { color: fg }]}>{title}</Text>}
    </Pressable>
  );
}

export function Field({ label, error, ...props }: TextInputProps & { label: string; error?: string }) {
  return (
    <View style={{ marginBottom: 14 }}>
      <Text style={s.label}>{label}</Text>
      <TextInput placeholderTextColor={colors.muted} style={[s.input, error ? { borderColor: colors.danger } : null]} {...props} />
      <ErrorText>{error}</ErrorText>
    </View>
  );
}

export const Card = ({ children, onPress }: { children: React.ReactNode; onPress?: () => void }) => (
  <Pressable onPress={onPress} disabled={!onPress} style={({ pressed }) => [s.card, pressed && onPress ? { opacity: 0.85 } : null]}>
    {children}
  </Pressable>
);

export function Chip({ label, active, onPress }: { label: string; active?: boolean; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} style={[s.chip, active && { backgroundColor: colors.accent, borderColor: colors.accent }]}>
      <Text style={{ color: active ? colors.onAccent : colors.text, fontWeight: "600", fontSize: 13 }}>{label}</Text>
    </Pressable>
  );
}

export const Badge = ({ label }: { label: string }) => (
  <View style={s.badge}><Text style={s.badgeText}>{label}</Text></View>
);

export const Center = ({ children }: { children: React.ReactNode }) => (
  <View style={{ flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: colors.bg }}>{children}</View>
);

const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  fill: { flex: 1, paddingHorizontal: 16 },
  scrollContent: { padding: 20, paddingBottom: 48, maxWidth: 560, width: "100%", alignSelf: "center" },
  brand: { color: colors.text, fontSize: 30, fontWeight: "800", letterSpacing: 0.5, marginBottom: 20 },
  h1: { color: colors.text, fontSize: 24, fontWeight: "800", marginBottom: 8 },
  p: { color: colors.text, fontSize: 15, lineHeight: 22, marginBottom: 8 },
  error: { color: colors.danger, fontSize: 13, marginTop: 4, marginBottom: 6 },
  btn: { borderRadius: radius.pill, paddingVertical: 14, paddingHorizontal: 20, alignItems: "center", marginTop: 6, marginBottom: 6 },
  btnText: { fontSize: 16, fontWeight: "700" },
  label: { color: colors.muted, fontSize: 13, marginBottom: 6 },
  input: { backgroundColor: colors.card, color: colors.text, borderWidth: 1, borderColor: colors.border, borderRadius: radius.input, paddingHorizontal: 14, paddingVertical: 12, fontSize: 16 },
  card: { backgroundColor: colors.card, borderRadius: radius.card, borderWidth: 1, borderColor: colors.border, padding: 14, marginBottom: 12 },
  chip: { borderWidth: 1, borderColor: colors.border, borderRadius: radius.pill, paddingHorizontal: 14, paddingVertical: 8, marginRight: 8 },
  badge: { backgroundColor: "#16241a", borderRadius: radius.pill, paddingHorizontal: 8, paddingVertical: 3, marginRight: 6 },
  badgeText: { color: colors.accent, fontSize: 11, fontWeight: "700" },
});
