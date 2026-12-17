import React, { useEffect, useState } from "react";
import { useRouter } from "expo-router";
import { ActivityIndicator, FlatList, Text, TextInput, View } from "react-native";
import { api } from "@/lib/api";
import type { Guide } from "@/lib/guides";
import { money } from "@/lib/format";
import { Badge, Button, Card, Chip, ErrorText, P, Screen } from "@/components/ui";
import { colors, radius } from "@/theme";

const FILTERS = [
  { label: "All", value: "" },
  { label: "Free", value: "free" },
  { label: "Paid", value: "paid" },
];

export default function Guides() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("");
  const [rows, setRows] = useState<Guide[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setError("");
    const t = setTimeout(() => {
      api<Guide[]>("/guides", { query: { q, paid: filter ? filter === "paid" : undefined } })
        .then(setRows)
        .catch((e) => { setError(e.message); setRows([]); });
    }, 300);
    return () => clearTimeout(t);
  }, [q, filter]);

  return (
    <Screen>
      <View style={{ paddingTop: 12 }}>
        <TextInput
          value={q}
          onChangeText={setQ}
          placeholder="Search study guides and how-tos..."
          placeholderTextColor={colors.muted}
          style={{ backgroundColor: colors.card, color: colors.text, borderWidth: 1, borderColor: colors.border, borderRadius: radius.input, padding: 12, fontSize: 16 }}
        />
        <View style={{ flexDirection: "row", marginVertical: 12 }}>
          {FILTERS.map((f) => <Chip key={f.value} label={f.label} active={filter === f.value} onPress={() => setFilter(f.value)} />)}
        </View>
      </View>
      <ErrorText>{error}</ErrorText>
      {rows === null ? (
        <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />
      ) : (
        <FlatList
          data={rows}
          keyExtractor={(g) => g.id}
          ListHeaderComponent={<Button title="Write a guide" onPress={() => router.push("/guide/new")} variant="ghost" />}
          ListEmptyComponent={<P muted>No guides yet. Be the first to write one.</P>}
          renderItem={({ item }) => (
            <Card onPress={() => router.push({ pathname: "/guide/[id]", params: { id: item.id } })}>
              <View style={{ flexDirection: "row", marginBottom: 6 }}>
                {item.paid ? <Badge label={money(item.price_cents)} /> : <Badge label="Free" />}
                {item.pro_library && <Badge label="In Pro library" />}
              </View>
              <Text style={{ color: colors.text, fontSize: 17, fontWeight: "700" }}>{item.title}</Text>
              <Text style={{ color: colors.muted, marginTop: 2 }}>
                {item.author_name}{item.institution_name ? ` \u00b7 ${item.institution_name}` : ""}
              </Text>
              {!!item.tags?.length && <Text style={{ color: colors.muted, marginTop: 6 }}>{item.tags.slice(0, 4).map((t) => `#${t}`).join("  ")}</Text>}
            </Card>
          )}
        />
      )}
    </Screen>
  );
}
