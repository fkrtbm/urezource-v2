import React, { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { ActivityIndicator, FlatList, Text, View } from "react-native";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Guide } from "@/lib/guides";
import { money } from "@/lib/format";
import { Badge, Button, Card, ErrorText, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

export default function MyGuides() {
  const router = useRouter();
  const { user } = useAuth();
  const [rows, setRows] = useState<Guide[] | null>(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [deleting, setDeleting] = useState("");

  const load = useCallback(() => {
    if (!user) return;
    api<Guide[]>("/guides", { query: { author_id: user.id } }).then(setRows).catch((e) => { setError(e.message); setRows([]); });
  }, [user]);
  useFocusEffect(load);

  async function remove(id: string) {
    setError("");
    try {
      const r = await api<{ sales_paused?: boolean }>(`/guides/${id}`, { method: "DELETE" });
      setNote(r.sales_paused ? "This guide has buyers, so it's no longer sold, but they keep access." : "Guide deleted.");
      setDeleting("");
      load();
    } catch (e: any) {
      setError(e.message);
    }
  }

  return (
    <Screen>
      <View style={{ paddingTop: 12 }}>
        <Button title="Write a guide" onPress={() => router.push("/guide/new")} />
        <Button title="Earnings" onPress={() => router.push("/earnings")} variant="ghost" />
      </View>
      <ErrorText>{error}</ErrorText>
      {note ? <P muted>{note}</P> : null}
      {rows === null ? (
        <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />
      ) : (
        <FlatList
          data={rows}
          keyExtractor={(g) => g.id}
          ListEmptyComponent={<P muted>You haven't written a guide yet.</P>}
          renderItem={({ item }) => (
            <Card onPress={() => router.push({ pathname: "/guide/[id]", params: { id: item.id } })}>
              <View style={{ flexDirection: "row", marginBottom: 6 }}>
                <Badge label={item.paid ? money(item.price_cents) : "Free"} />
                {item.pro_library && <Badge label="In Pro library" />}
              </View>
              <Text style={{ color: colors.text, fontSize: 16, fontWeight: "700" }}>{item.title}</Text>
              <Text style={{ color: colors.muted, marginTop: 4 }}>{item.purchases ?? 0} sold \u00b7 {item.bookmarks ?? 0} saves</Text>
              <Button title="Edit" onPress={() => router.push({ pathname: "/guide/edit/[id]", params: { id: item.id } })} variant="ghost" />
              {deleting === item.id ? (
                <>
                  <Button title="Yes, remove this guide" onPress={() => remove(item.id)} variant="danger" />
                  <Button title="Keep it" onPress={() => setDeleting("")} variant="ghost" />
                </>
              ) : (
                <Button title="Remove" onPress={() => setDeleting(item.id)} variant="ghost" />
              )}
            </Card>
          )}
        />
      )}
    </Screen>
  );
}
