import React, { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { ActivityIndicator, FlatList, Text, View } from "react-native";
import { api } from "@/lib/api";
import type { Listing } from "@/lib/types";
import { money } from "@/lib/format";
import { Badge, Button, Card, ErrorText, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

type Row = Listing & { status: string };

const LABEL: Record<string, string> = {
  active: "Live",
  paused: "Paused",
  pending_payouts: "Needs payout setup",
  held: "Under review",
};

export default function MyListings() {
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState("");
  const [busyId, setBusyId] = useState("");

  const load = useCallback(() => {
    api<Row[]>("/my/listings").then(setRows).catch((e) => { setError(e.message); setRows([]); });
  }, []);
  useFocusEffect(load);

  async function run(id: string, fn: () => Promise<unknown>) {
    setError("");
    setBusyId(id);
    try {
      await fn();
      setDeleting("");
      load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusyId("");
    }
  }

  return (
    <Screen>
      <View style={{ paddingTop: 12 }}>
        <Button title="New listing" onPress={() => router.push("/listing/new")} />
      </View>
      <ErrorText>{error}</ErrorText>
      {rows === null ? (
        <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />
      ) : (
        <FlatList
          data={rows}
          keyExtractor={(l) => l.id}
          ListEmptyComponent={<P muted>You haven't listed anything yet.</P>}
          renderItem={({ item }) => (
            <Card>
              <View style={{ flexDirection: "row", marginBottom: 6 }}><Badge label={LABEL[item.status] ?? item.status} /></View>
              <Text style={{ color: colors.text, fontSize: 16, fontWeight: "700" }}>{item.title}</Text>
              <Text style={{ color: colors.accent, fontWeight: "800", marginTop: 4 }}>
                {money(item.price_cents)}{item.listing_type === "rental" && item.price_cents > 0 ? " / day" : ""}
              </Text>
              {item.status === "pending_payouts" && <P muted style={{ marginTop: 6 }}>Hidden until your payout setup is finished.</P>}
              <Button title="Edit" onPress={() => router.push({ pathname: "/listing/edit/[id]", params: { id: item.id } })} variant="ghost" />
              {(item.status === "active" || item.status === "paused") && (
                <Button
                  title={item.status === "active" ? "Pause" : "Resume"}
                  onPress={() => run(item.id, () => api(`/listings/${item.id}`, { method: "PATCH", body: { status: item.status === "active" ? "paused" : "active" } }))}
                  loading={busyId === item.id}
                  variant="ghost"
                />
              )}
              {deleting === item.id ? (
                <>
                  <Button title="Yes, delete this listing" onPress={() => run(item.id, () => api(`/listings/${item.id}`, { method: "DELETE" }))} loading={busyId === item.id} variant="danger" />
                  <Button title="Keep it" onPress={() => setDeleting("")} variant="ghost" />
                </>
              ) : (
                <Button title="Delete" onPress={() => setDeleting(item.id)} variant="ghost" />
              )}
            </Card>
          )}
        />
      )}
    </Screen>
  );
}
