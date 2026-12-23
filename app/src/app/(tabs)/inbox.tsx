import React, { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { ActivityIndicator, FlatList, Text, View } from "react-native";
import { api } from "@/lib/api";
import { appPath } from "@/lib/links";
import { Button, Card, Chip, ErrorText, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

type Conv = { id: string; other_name: string; last_message: string | null; last_at: string; unread: number };
type Notif = { id: string; title: string; body: string; link?: string | null; read: boolean; created_at: string };
type NotifData = { items: Notif[]; unread: number };

export default function Inbox() {
  const router = useRouter();
  const [tab, setTab] = useState<"messages" | "alerts">("messages");
  const [convs, setConvs] = useState<Conv[] | null>(null);
  const [notifs, setNotifs] = useState<NotifData | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<Conv[]>("/conversations").then(setConvs).catch((e) => { setError(e.message); setConvs([]); });
    api<NotifData>("/notifications").then(setNotifs).catch(() => setNotifs({ items: [], unread: 0 }));
  }, []);
  useFocusEffect(load);

  const unreadChats = (convs ?? []).reduce((n, c) => n + c.unread, 0);

  async function open(n: Notif) {
    api(`/notifications/${n.id}/read`, { method: "POST", body: {} }).catch(() => {});
    const path = appPath(n.link);
    if (path) router.push(path as any);
    else load();
  }

  async function readAll() {
    await api("/notifications/read-all", { method: "POST", body: {} }).catch(() => {});
    load();
  }

  return (
    <Screen>
      <View style={{ flexDirection: "row", paddingTop: 12, marginBottom: 8 }}>
        <Chip label={`Messages${unreadChats ? ` (${unreadChats})` : ""}`} active={tab === "messages"} onPress={() => setTab("messages")} />
        <Chip label={`Alerts${notifs?.unread ? ` (${notifs.unread})` : ""}`} active={tab === "alerts"} onPress={() => setTab("alerts")} />
      </View>
      <ErrorText>{error}</ErrorText>
      {convs === null || notifs === null ? (
        <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />
      ) : tab === "messages" ? (
        <FlatList
          data={convs}
          keyExtractor={(c) => c.id}
          ListEmptyComponent={<P muted>No messages yet. Tap "Message seller" on a listing to start one.</P>}
          renderItem={({ item }) => (
            <Card onPress={() => router.push({ pathname: "/conversation/[id]", params: { id: item.id } })}>
              <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
                <Text style={{ color: colors.text, fontSize: 16, fontWeight: item.unread ? "800" : "600" }}>{item.other_name}</Text>
                {item.unread > 0 && <Text style={{ color: colors.accent, fontWeight: "800" }}>{item.unread} new</Text>}
              </View>
              <Text numberOfLines={1} style={{ color: colors.muted, marginTop: 4 }}>{item.last_message}</Text>
            </Card>
          )}
        />
      ) : (
        <FlatList
          data={notifs.items}
          keyExtractor={(n) => n.id}
          ListHeaderComponent={notifs.unread > 0 ? <Button title="Mark all as read" onPress={readAll} variant="ghost" /> : undefined}
          ListEmptyComponent={<P muted>You're all caught up.</P>}
          renderItem={({ item }) => (
            <Card onPress={() => open(item)}>
              <Text style={{ color: colors.text, fontWeight: item.read ? "600" : "800" }}>{item.title}</Text>
              <Text style={{ color: colors.muted, marginTop: 4 }}>{item.body}</Text>
              <Text style={{ color: colors.muted, marginTop: 4, fontSize: 12 }}>{new Date(item.created_at).toLocaleString()}</Text>
            </Card>
          )}
        />
      )}
    </Screen>
  );
}
