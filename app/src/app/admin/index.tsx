import React, { useState } from "react";
import { useRouter } from "expo-router";
import { api } from "@/lib/api";
import { Button, Card, ErrorText, H1, P, Screen } from "@/components/ui";

type PayoutResult = { paid: { cents: number }[]; skipped: { reason: string }[] };

function lastMonth(): string {
  const d = new Date();
  d.setUTCDate(1);
  d.setUTCMonth(d.getUTCMonth() - 1);
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}

export default function AdminHome() {
  const router = useRouter();
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");

  async function run(key: string, fn: () => Promise<string>) {
    setError("");
    setMsg("");
    setBusy(key);
    try {
      setMsg(await fn());
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  return (
    <Screen scroll>
      <H1>Admin</H1>
      <Card>
        <Button title="Support requests" onPress={() => router.push("/admin/support" as any)} variant="ghost" />
        <Button title="Reports" onPress={() => router.push("/admin/reports")} variant="ghost" />
        <Button title="School verification" onPress={() => router.push("/admin/schools")} variant="ghost" />
        <Button title="Booking disputes" onPress={() => router.push("/admin/disputes")} variant="ghost" />
      </Card>
      <Card>
        <P>Close last month's Pro pool. Run this once a month, after the month has ended.</P>
        <Button
          title={`Close Pro pool for ${lastMonth()}`}
          loading={busy === "pool"}
          variant="ghost"
          onPress={() => run("pool", async () => {
            const r = await api<{ payouts: unknown[] }>(`/admin/pro-pool/${lastMonth()}`, { method: "POST", body: {} });
            return `Pool closed. ${r.payouts.length} author earnings created.`;
          })}
        />
      </Card>
      <Card>
        <P>Send pending Guide earnings to authors through Stripe. Your Stripe balance needs enough funds first.</P>
        <Button
          title="Pay out author earnings"
          loading={busy === "payout"}
          variant="ghost"
          onPress={() => run("payout", async () => {
            const r = await api<PayoutResult>("/admin/author-payouts/run", { method: "POST", body: {} });
            const total = r.paid.reduce((n, p) => n + p.cents, 0);
            return `Paid ${r.paid.length} author(s), $${(total / 100).toFixed(2)} in total. Skipped ${r.skipped.length}.`;
          })}
        />
      </Card>
      <ErrorText>{error}</ErrorText>
      {msg ? <P muted>{msg}</P> : null}
    </Screen>
  );
}
