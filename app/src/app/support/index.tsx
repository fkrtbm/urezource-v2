import React, { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { ActivityIndicator, FlatList, Pressable, Text, View } from "react-native";
import { api } from "@/lib/api";
import { Badge, Button, Card, ErrorText, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

type Status = "open" | "answered" | "resolved";
type Ticket = { id: string; subject: string; status: Status; updated_at: string; preview: string; unread: boolean };

const STATUS: Record<Status, string> = { open: "Waiting for us", answered: "Answered", resolved: "Resolved" };

export default function SupportList() {
  const router = useRouter();
  const [rows, setRows] = useState<Ticket[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<Ticket[]>("/support/tickets").then(setRows).catch((e) => { setError(e.message); setRows([]); });
  }, []);
  useFocusEffect(load);

  return (
    <Screen>
      <View style={{ paddingTop: 12 }}>
        <P muted>Questions about a booking, a payment or your account? Send us a request and we'll reply here.</P>
        <Button title="New request" icon="add-circle" onPress={() => router.push("/support/new" as any)} />
      </View>
      <ErrorText>{error}</ErrorText>
      {rows === null ? (
        <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />
      ) : (
        <FlatList
          data={rows}
          keyExtractor={(t) => t.id}
          contentContainerStyle={{ paddingTop: 12 }}
          ListEmptyComponent={<P muted>You haven't sent any requests.</P>}
          renderItem={({ item }) => (
            <Pressable onPress={() => router.push(`/support/${item.id}` as any)}>
              <Card>
                <View style={{ flexDirection: "row", marginBottom: 6 }}>
                  <Badge label={STATUS[item.status]} />
                  {item.unread ? <Badge label="New reply" /> : null}
                </View>
                <Text style={{ color: colors.text, fontWeight: "700", marginBottom: 4 }}>{item.subject}</Text>
                <Text style={{ color: colors.muted }} numberOfLines={2}>{item.preview}</Text>
                <Text style={{ color: colors.muted, marginTop: 6, fontSize: 12 }}>{new Date(item.updated_at).toLocaleString()}</Text>
              </Card>
            </Pressable>
          )}
        />
      )}
    </Screen>
  );
}
