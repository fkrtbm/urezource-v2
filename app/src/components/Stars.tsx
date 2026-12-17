import React from "react";
import { Text } from "react-native";
import { colors } from "@/theme";

export function Stars({ avg, count }: { avg?: number; count?: number }) {
  if (!count) return <Text style={{ color: colors.muted, marginBottom: 6 }}>No reviews yet</Text>;
  return <Text style={{ color: colors.text, marginBottom: 6 }}>{"\u2605"} {(avg ?? 0).toFixed(1)} ({count} review{count === 1 ? "" : "s"})</Text>;
}
