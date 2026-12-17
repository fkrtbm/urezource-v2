import React, { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { ActivityIndicator, FlatList, Text, View } from "react-native";
import { api } from "@/lib/api";
import { Badge, Button, Card, ErrorText, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

type Report = {
  id: string;
  target_type: "listing" | "guide" | "user" | "booking";
  target_id: string;
  subject_user_id: string;
  reason: string;
  note?: string | null;
  created_at: string;
};

export default function AdminReports() {
  const router = useRouter();
  const [rows, setRows] = useState<Report[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");

  const load = useCallback(() => {
    api<Report[]>("/admin/reports").then(setRows).catch((e) => { setError(e.message); setRows([]); });
  }, []);
  useFocusEffect(load);

  async function resolve(id: string, action: "dismiss" | "remove_content" | "suspend_user") {
    setError("");
    setBusy(id + action);
    try {
      await api(`/admin/reports/${id}/resolve`, { method: "POST", body: { action } });
      load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  function view(r: Report) {
    if (r.target_type === "listing") router.push({ pathname: "/listing/[id]", params: { id: r.target_id } });
    if (r.target_type === "guide") router.push({ pathname: "/guide/[id]", params: { id: r.target_id } });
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
          ListEmptyComponent={<P muted>No open reports.</P>}
          renderItem={({ item }) => (
            <Card>
              <View style={{ flexDirection: "row", marginBottom: 6 }}>
                <Badge label={item.target_type} />
                <Badge label={item.reason.replace(/_/g, " ")} />
              </View>
              {item.note ? <Text style={{ color: colors.text, marginBottom: 6 }}>{item.note}</Text> : null}
              <Text style={{ color: colors.muted, marginBottom: 6 }}>{new Date(item.created_at).toLocaleString()}</Text>
              {(item.target_type === "listing" || item.target_type === "guide") && <Button title="View" onPress={() => view(item)} variant="ghost" />}
              <Button title="Dismiss" onPress={() => resolve(item.id, "dismiss")} loading={busy === item.id + "dismiss"} variant="ghost" />
              {(item.target_type === "listing" || item.target_type === "guide") && (
                <Button title="Remove content" onPress={() => resolve(item.id, "remove_content")} loading={busy === item.id + "remove_content"} variant="danger" />
              )}
              <Button title="Suspend user" onPress={() => resolve(item.id, "suspend_user")} loading={busy === item.id + "suspend_user"} variant="danger" />
            </Card>
          )}
        />
      )}
    </Screen>
  );
}
