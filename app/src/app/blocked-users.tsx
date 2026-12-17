import React, { useCallback, useState } from "react";
import { useFocusEffect } from "expo-router";
import { ActivityIndicator, FlatList, Text } from "react-native";
import { api } from "@/lib/api";
import { Button, Card, ErrorText, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

type Blocked = { id: string; display_name: string };

export default function BlockedUsers() {
  const [rows, setRows] = useState<Blocked[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<Blocked[]>("/blocks").then(setRows).catch((e) => { setError(e.message); setRows([]); });
  }, []);
  useFocusEffect(load);

  async function unblock(id: string) {
    setError("");
    try {
      await api(`/blocks/${id}`, { method: "DELETE" });
      load();
    } catch (e: any) {
      setError(e.message);
    }
  }

  return (
    <Screen>
      <ErrorText>{error}</ErrorText>
      {rows === null ? (
        <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />
      ) : (
        <FlatList
          data={rows}
          keyExtractor={(u) => u.id}
          contentContainerStyle={{ paddingTop: 12 }}
          ListEmptyComponent={<P muted>You haven't blocked anyone.</P>}
          renderItem={({ item }) => (
            <Card>
              <Text style={{ color: colors.text, fontSize: 16, fontWeight: "700" }}>{item.display_name}</Text>
              <Button title="Unblock" onPress={() => unblock(item.id)} variant="ghost" />
            </Card>
          )}
        />
      )}
    </Screen>
  );
}
