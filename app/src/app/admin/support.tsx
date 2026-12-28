import React, { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { ActivityIndicator, FlatList, Pressable, Text, View } from "react-native";
import { api } from "@/lib/api";
import { Badge, Button, Card, ErrorText, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

type Status = "open" | "answered" | "resolved";
type Row = { id: string; subject: string; category: string; status: Status; updated_at: string; preview: string; user_name: string };

const STATUS: Record<Status, string> = { open: "Needs reply", answered: "Answered", resolved: "Resolved" };

export default function AdminSupport() {
  const router = useRouter();
  const [view, setView] = useState<"active" | "resolved">("active");
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    setRows(null);
    api<Row[]>("/admin/support", { query: { view } }).then(setRows).catch((e) => { setError(e.message); setRows([]); });
  }, [view]);
  useFocusEffect(load);

  return (
    <Screen>
      <View style={{ paddingTop: 12 }}>
        <Button title="Open requests" onPress={() => setView("active")} variant={view === "active" ? "primary" : "ghost"} />
        <Button title="Resolved" onPress={() => setView("resolved")} variant={view === "resolved" ? "primary" : "ghost"} />
      </View>
      <ErrorText>{error}</ErrorText>
      {rows === null ? (
        <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />
      ) : (
        <FlatList
          data={rows}
          keyExtractor={(r) => r.id}
          contentContainerStyle={{ paddingTop: 12 }}
          ListEmptyComponent={<P muted>{view === "active" ? "No open requests." : "Nothing resolved yet."}</P>}
          renderItem={({ item }) => (
            <Pressable onPress={() => router.push(`/admin/ticket/${item.id}` as any)}>
              <Card>
                <View style={{ flexDirection: "row", marginBottom: 6 }}>
                  <Badge label={STATUS[item.status]} />
                  <Badge label={item.category} />
                </View>
                <Text style={{ color: colors.text, fontWeight: "700", marginBottom: 4 }}>{item.subject}</Text>
                <Text style={{ color: colors.muted }}>{item.user_name}</Text>
                <Text style={{ color: colors.muted, marginTop: 4 }} numberOfLines={2}>{item.preview}</Text>
                <Text style={{ color: colors.muted, marginTop: 6, fontSize: 12 }}>{new Date(item.updated_at).toLocaleString()}</Text>
              </Card>
            </Pressable>
          )}
        />
      )}
    </Screen>
  );
}
