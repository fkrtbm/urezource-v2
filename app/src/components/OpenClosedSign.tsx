import React from "react";
import { Text, View } from "react-native";

export function OpenClosedSign({ status }: { status?: string | null }) {
  if (status !== "open" && status !== "closed") return null;
  const open = status === "open";
  const tint = open ? "#22C55E" : "#EF4444";
  return (
    <View
      accessibilityLabel={open ? "Open for orders" : "Closed for orders"}
      style={{
        alignSelf: "flex-start", flexDirection: "row", alignItems: "center", borderWidth: 1.5, borderColor: tint,
        borderRadius: 8, paddingVertical: 4, paddingHorizontal: 10, marginBottom: 8, backgroundColor: "#000",
      }}
    >
      <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: tint, marginRight: 8 }} />
      <Text style={{ color: tint, fontWeight: "800", letterSpacing: 2, fontSize: 12 }}>{open ? "OPEN" : "CLOSED"}</Text>
    </View>
  );
}
