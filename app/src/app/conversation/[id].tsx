import React, { useCallback, useEffect, useRef, useState } from "react";
import { Stack, useLocalSearchParams } from "expo-router";
import { FlatList, KeyboardAvoidingView, Platform, Text, TextInput, View } from "react-native";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ReportBlock } from "@/components/ReportBlock";
import { Button, ErrorText, P } from "@/components/ui";
import { colors, radius } from "@/theme";

type Msg = { id: string; sender_id: string; text: string; created_at: string; auto?: boolean };
type Data = { messages: Msg[]; other_id: string; other_name: string; blocked: boolean };

export default function Conversation() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { user } = useAuth();
  const [data, setData] = useState<Data | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [warning, setWarning] = useState("");
  const [sending, setSending] = useState(false);
  const [safety, setSafety] = useState(false);
  const list = useRef<FlatList<Msg>>(null);

  const load = useCallback(() => {
    api<Data>(`/conversations/${id}/messages`).then(setData).catch((e) => setError(e.message));
  }, [id]);

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [load]);

  async function send() {
    const t = text.trim();
    if (!t || sending) return;
    setSending(true);
    setError("");
    try {
      const m = await api<Msg & { warning?: string }>(`/conversations/${id}/messages`, { body: { text: t } });
      setText("");
      setWarning(m.warning ?? "");
      load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSending(false);
    }
  }

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: colors.bg }} behavior={Platform.OS === "ios" ? "padding" : undefined} keyboardVerticalOffset={90}>
      <Stack.Screen options={{ title: data?.other_name ?? "" }} />
      <FlatList
        ref={list}
        data={data?.messages ?? []}
        keyExtractor={(m) => m.id}
        contentContainerStyle={{ padding: 16 }}
        onContentSizeChange={() => list.current?.scrollToEnd({ animated: false })}
        ListHeaderComponent={
          <View>
            <Button title={safety ? "Hide" : "Report or block"} onPress={() => setSafety(!safety)} variant="ghost" />
            {safety && data && <ReportBlock targetType="user" targetId={data.other_id} subjectUserId={data.other_id} />}
          </View>
        }
        ListEmptyComponent={<P muted>Say hello. Keep payments inside uRezource so you're protected.</P>}
        renderItem={({ item }) => {
          const mine = item.sender_id === user?.id;
          return (
            <View style={{ alignItems: mine ? "flex-end" : "flex-start", marginBottom: 8 }}>
              <View style={{ maxWidth: "80%", backgroundColor: mine ? colors.accent : colors.card, borderRadius: radius.input, padding: 10 }}>
                <Text style={{ color: mine ? "#000" : colors.text }}>{item.text}</Text>
              </View>
              {item.auto ? <Text style={{ color: colors.muted, fontSize: 11, marginTop: 2 }}>Automatic greeting</Text> : null}
            </View>
          );
        }}
      />
      <View style={{ padding: 12, borderTopWidth: 1, borderTopColor: colors.border }}>
        {warning ? <P muted>{warning}</P> : null}
        <ErrorText>{error}</ErrorText>
        {data?.blocked ? (
          <P muted>You can't message this person.</P>
        ) : (
          <View style={{ flexDirection: "row", alignItems: "flex-end" }}>
            <TextInput
              value={text}
              onChangeText={setText}
              placeholder="Message"
              placeholderTextColor={colors.muted}
              multiline
              maxLength={2000}
              style={{ flex: 1, color: colors.text, backgroundColor: colors.card, borderRadius: radius.input, padding: 10, maxHeight: 120, marginRight: 8 }}
            />
            <Button title="Send" onPress={send} loading={sending} disabled={!text.trim()} />
          </View>
        )}
      </View>
    </KeyboardAvoidingView>
  );
}
