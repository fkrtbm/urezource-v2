import React, { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { ActivityIndicator, FlatList, Text, View } from "react-native";
import { api } from "@/lib/api";
import { Badge, Button, Card, ErrorText, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

type Dispute = { id: string; booking_id: string; reason: string; note?: string | null; created_at: string };
type Action = "release" | "refund_full";

export default function AdminDisputes() {
  const router = useRouter();
  const [rows, setRows] = useState<Dispute[] | null>(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState("");
  const [busy, setBusy] = useState("");

  const load = useCallback(() => {
    api<Dispute[]>("/admin/disputes").then(setRows).catch((e) => { setError(e.message); setRows([]); });
  }, []);
  useFocusEffect(load);

  async function resolve(d: Dispute, action: Action) {
    setError("");
    setBusy(d.id);
    try {
      await api(`/admin/bookings/${d.booking_id}/resolve`, { method: "POST", body: { action } });
      setPending("");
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
          keyExtractor={(d) => d.id}
          contentContainerStyle={{ paddingTop: 12 }}
          ListEmptyComponent={<P muted>No open disputes.</P>}
          renderItem={({ item }) => (
            <Card>
              <View style={{ flexDirection: "row", marginBottom: 6 }}><Badge label={item.reason.replace(/_/g, " ")} /></View>
              {item.note ? <Text style={{ color: colors.text, marginBottom: 6 }}>{item.note}</Text> : null}
              <Text style={{ color: colors.muted, marginBottom: 6 }}>{new Date(item.created_at).toLocaleString()}</Text>
              <Button title="View booking" onPress={() => router.push({ pathname: "/booking/[id]", params: { id: item.booking_id } })} variant="ghost" />
              {pending.startsWith(item.id) ? (
                <>
                  <P>{pending.endsWith("release") ? "Pay the seller in full?" : "Refund the customer in full?"}</P>
                  <Button title="Yes, do it" onPress={() => resolve(item, pending.endsWith("release") ? "release" : "refund_full")} loading={busy === item.id} variant="danger" />
                  <Button title="Not yet" onPress={() => setPending("")} variant="ghost" />
                </>
              ) : (
                <>
                  <Button title="Pay the seller" onPress={() => setPending(`${item.id}:release`)} variant="ghost" />
                  <Button title="Refund the customer" onPress={() => setPending(`${item.id}:refund`)} variant="ghost" />
                </>
              )}
            </Card>
          )}
        />
      )}
    </Screen>
  );
}
