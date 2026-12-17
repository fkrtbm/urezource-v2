import React, { useEffect, useState } from "react";
import { useRouter } from "expo-router";
import { ActivityIndicator, FlatList, ScrollView, Text, TextInput, View } from "react-native";
import { api } from "@/lib/api";
import type { Listing } from "@/lib/types";
import { money } from "@/lib/format";
import { Badge, Card, Chip, ErrorText, P, Screen } from "@/components/ui";
import { colors, radius } from "@/theme";

const TYPES = [
  { label: "All", value: "" },
  { label: "Services", value: "service" },
  { label: "Rentals", value: "rental" },
];

export default function Browse() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [rows, setRows] = useState<Listing[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setError("");
    const t = setTimeout(() => {
      api<Listing[]>("/listings", { query: { q, listing_type: type } })
        .then(setRows)
        .catch((e) => { setError(e.message); setRows([]); });
    }, 300);
    return () => clearTimeout(t);
  }, [q, type]);

  return (
    <Screen>
      <View style={{ paddingTop: 12 }}>
        <TextInput
          value={q}
          onChangeText={setQ}
          placeholder="Search tutoring, bikes, moving help..."
          placeholderTextColor={colors.muted}
          style={{ backgroundColor: colors.card, color: colors.text, borderWidth: 1, borderColor: colors.border, borderRadius: radius.input, padding: 12, fontSize: 16 }}
        />
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginVertical: 12 }}>
          {TYPES.map((t) => <Chip key={t.value} label={t.label} active={type === t.value} onPress={() => setType(t.value)} />)}
        </ScrollView>
      </View>
      <ErrorText>{error}</ErrorText>
      {rows === null ? (
        <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />
      ) : (
        <FlatList
          data={rows}
          keyExtractor={(l) => l.id}
          ListEmptyComponent={<P muted>Nothing here yet. Try another search.</P>}
          renderItem={({ item }) => (
            <Card onPress={() => router.push({ pathname: "/listing/[id]", params: { id: item.id } })}>
              <View style={{ flexDirection: "row", marginBottom: 6 }}>
                {item.is_boosted && <Badge label="Boosted" />}
                {item.provider_pro && <Badge label="Pro" />}
                {item.provider_verified && <Badge label="Verified student" />}
              </View>
              <Text style={{ color: colors.text, fontSize: 17, fontWeight: "700" }}>{item.title}</Text>
              <Text style={{ color: colors.muted, marginTop: 2 }}>
                {item.provider_name}{item.institution_name ? ` \u00b7 ${item.institution_name}` : ""}
              </Text>
              <View style={{ flexDirection: "row", justifyContent: "space-between", marginTop: 10 }}>
                <Text style={{ color: colors.accent, fontWeight: "800", fontSize: 16 }}>
                  {money(item.price_cents)}{item.listing_type === "rental" && item.price_cents > 0 ? " / day" : ""}
                </Text>
                {!!item.rating_count && <Text style={{ color: colors.muted }}>\u2605 {item.rating_avg?.toFixed(1)} ({item.rating_count})</Text>}
              </View>
            </Card>
          )}
        />
      )}
    </Screen>
  );
}
