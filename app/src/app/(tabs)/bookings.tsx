import React, { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { ActivityIndicator, FlatList, Text, View } from "react-native";
import { api } from "@/lib/api";
import type { Booking } from "@/lib/types";
import { money } from "@/lib/format";
import { statusLabel, whenText } from "@/lib/bookingText";
import { Badge, Card, Chip, ErrorText, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

export default function Bookings() {
  const router = useRouter();
  const [role, setRole] = useState<"customer" | "provider">("customer");
  const [rows, setRows] = useState<Booking[] | null>(null);
  const [error, setError] = useState("");

  useFocusEffect(
    useCallback(() => {
      setRows(null);
      setError("");
      api<Booking[]>("/bookings", { query: { role } })
        .then(setRows)
        .catch((e) => { setError(e.message); setRows([]); });
    }, [role]),
  );

  const asProvider = role === "provider";
  return (
    <Screen>
      <View style={{ flexDirection: "row", paddingTop: 12, paddingBottom: 12 }}>
        <Chip label="My bookings" active={!asProvider} onPress={() => setRole("customer")} />
        <Chip label="Requests to me" active={asProvider} onPress={() => setRole("provider")} />
      </View>
      <ErrorText>{error}</ErrorText>
      {rows === null ? (
        <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />
      ) : (
        <FlatList
          data={rows}
          keyExtractor={(b) => b.id}
          ListEmptyComponent={<P muted>{asProvider ? "No requests yet." : "You haven't booked anything yet."}</P>}
          renderItem={({ item }) => (
            <Card onPress={() => router.push({ pathname: "/booking/[id]", params: { id: item.id } })}>
              <View style={{ flexDirection: "row", marginBottom: 6 }}><Badge label={statusLabel(item, asProvider)} /></View>
              <Text style={{ color: colors.text, fontSize: 16, fontWeight: "700" }}>{item.listing_title}</Text>
              <Text style={{ color: colors.muted, marginTop: 2 }}>{asProvider ? item.customer_name : item.provider_name}</Text>
              <Text style={{ color: colors.muted, marginTop: 2 }}>{whenText(item)}</Text>
              <Text style={{ color: colors.accent, fontWeight: "800", marginTop: 8 }}>
                {asProvider ? money(item.net_cents) : money(item.total_cents)}
              </Text>
            </Card>
          )}
        />
      )}
    </Screen>
  );
}
