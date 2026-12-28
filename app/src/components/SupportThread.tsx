import React from "react";
import { Text } from "react-native";
import { Card } from "@/components/ui";
import { colors } from "@/theme";

export type SupportMessage = { id: string; from: "user" | "staff"; text: string; created_at: string };

export function Thread({ messages, viewer, userName }: { messages: SupportMessage[]; viewer: "user" | "staff"; userName: string }) {
  return (
    <>
      {messages.map((m) => {
        const mine = m.from === viewer;
        const who = mine ? "You" : m.from === "staff" ? "uRezource Support" : userName;
        return (
          <Card key={m.id}>
            <Text style={{ color: mine ? colors.accent : colors.muted, fontSize: 13, marginBottom: 4 }}>
              {who}  {new Date(m.created_at).toLocaleString()}
            </Text>
            <Text style={{ color: colors.text }}>{m.text}</Text>
          </Card>
        );
      })}
    </>
  );
}
