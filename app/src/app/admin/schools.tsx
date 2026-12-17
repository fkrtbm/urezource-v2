import React, { useCallback, useState } from "react";
import { useFocusEffect } from "expo-router";
import { ActivityIndicator, FlatList, Text } from "react-native";
import { api } from "@/lib/api";
import { Button, Card, ErrorText, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

type Row = { id: string; display_name: string; school_email: string };

export default function AdminSchools() {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");

  const load = useCallback(() => {
    api<Row[]>("/admin/school-reviews").then(setRows).catch((e) => { setError(e.message); setRows([]); });
  }, []);
  useFocusEffect(load);

  async function decide(id: string, action: "approve" | "reject") {
    setError("");
    setBusy(id + action);
    try {
      await api(`/admin/school-reviews/${id}`, { method: "POST", body: { action } });
      load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy("");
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
          keyExtractor={(r) => r.id}
          contentContainerStyle={{ paddingTop: 12 }}
          ListEmptyComponent={<P muted>No school emails waiting for review.</P>}
          renderItem={({ item }) => (
            <Card>
              <Text style={{ color: colors.text, fontWeight: "700" }}>{item.display_name}</Text>
              <Text style={{ color: colors.muted, marginVertical: 4 }}>{item.school_email}</Text>
              <Button title="Approve" onPress={() => decide(item.id, "approve")} loading={busy === item.id + "approve"} />
              <Button title="Reject" onPress={() => decide(item.id, "reject")} loading={busy === item.id + "reject"} variant="ghost" />
            </Card>
          )}
        />
      )}
    </Screen>
  );
}
