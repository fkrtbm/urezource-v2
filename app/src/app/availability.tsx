import React, { useEffect, useState } from "react";
import { View } from "react-native";
import { useRouter } from "expo-router";
import { api } from "@/lib/api";
import { Button, ErrorText, Field, H1, P, Screen } from "@/components/ui";

const DAYS: [string, string][] = [
  ["mon", "Monday"], ["tue", "Tuesday"], ["wed", "Wednesday"], ["thu", "Thursday"],
  ["fri", "Friday"], ["sat", "Saturday"], ["sun", "Sunday"],
];

type Win = { on: boolean; start: string; end: string };
type Saved = { tz: string; weekly: Record<string, { start: string; end: string }>; days_off: string[]; zones: Record<string, string> };

const blank = (): Record<string, Win> => Object.fromEntries(DAYS.map(([k]) => [k, { on: false, start: "09:00", end: "17:00" }]));

function norm(t: string): string {
  const m = t.trim().match(/^(\d{1,2}):(\d{2})$/);
  return m ? `${m[1].padStart(2, "0")}:${m[2]}` : t.trim();
}

export default function Availability() {
  const router = useRouter();
  const [tz, setTz] = useState("America/Toronto");
  const [zones, setZones] = useState<Record<string, string>>({});
  const [days, setDays] = useState<Record<string, Win>>(blank());
  const [off, setOff] = useState<string[]>([]);
  const [newOff, setNewOff] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  function apply(s: Saved) {
    setTz(s.tz);
    setZones(s.zones);
    setOff(s.days_off);
    setDays((prev) => {
      const next = { ...prev };
      for (const [k] of DAYS) {
        const w = s.weekly[k];
        next[k] = w ? { on: true, start: w.start, end: w.end } : { ...prev[k], on: false };
      }
      return next;
    });
  }

  useEffect(() => {
    api<Saved>("/me/availability").then(apply).catch((e) => setError(e.message));
  }, []);

  function setDay(k: string, patch: Partial<Win>) {
    setSaved(false);
    setDays((d) => ({ ...d, [k]: { ...d[k], ...patch } }));
  }

  function addOff() {
    const d = newOff.trim();
    if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) {
      setError("Enter a day off like 2027-01-15");
      return;
    }
    setError("");
    setSaved(false);
    setOff((o) => (o.includes(d) ? o : [...o, d].sort()));
    setNewOff("");
  }

  async function save() {
    setError("");
    setSaved(false);
    setBusy(true);
    try {
      const weekly: Record<string, { start: string; end: string }> = {};
      for (const [k] of DAYS) if (days[k].on) weekly[k] = { start: norm(days[k].start), end: norm(days[k].end) };
      apply(await api<Saved>("/me/availability", { method: "PUT", body: { tz, weekly, days_off: off } }));
      setSaved(true);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen scroll>
      <H1>Availability</H1>
      <P muted>Choose the days and hours you take bookings. Students can only request a time inside them. If you turn on no days, you're open any time.</P>
      <P muted>Time zone</P>
      {Object.entries(zones).map(([id, label]) => (
        <Button key={id} title={label} onPress={() => { setTz(id); setSaved(false); }} variant={tz === id ? "primary" : "ghost"} />
      ))}
      <P muted>Weekly hours (24-hour times, like 09:00 and 17:00)</P>
      {DAYS.map(([k, label]) => (
        <View key={k}>
          <Button title={`${label}: ${days[k].on ? "open" : "closed"}`} onPress={() => setDay(k, { on: !days[k].on })} variant={days[k].on ? "primary" : "ghost"} />
          {days[k].on && (
            <View style={{ flexDirection: "row" }}>
              <View style={{ flex: 1, marginRight: 8 }}>
                <Field label="From" value={days[k].start} onChangeText={(v) => setDay(k, { start: v })} keyboardType="numbers-and-punctuation" maxLength={5} />
              </View>
              <View style={{ flex: 1 }}>
                <Field label="Until" value={days[k].end} onChangeText={(v) => setDay(k, { end: v })} keyboardType="numbers-and-punctuation" maxLength={5} />
              </View>
            </View>
          )}
        </View>
      ))}
      <P muted>Days off (no bookings on these days)</P>
      {off.map((d) => (
        <Button key={d} title={`Remove ${d}`} onPress={() => { setOff((o) => o.filter((x) => x !== d)); setSaved(false); }} variant="ghost" />
      ))}
      <Field label="Add a day off" value={newOff} onChangeText={setNewOff} placeholder="2027-01-15" autoCapitalize="none" keyboardType="numbers-and-punctuation" maxLength={10} />
      <Button title="Add day off" onPress={addOff} variant="ghost" disabled={!newOff.trim()} />
      <ErrorText>{error}</ErrorText>
      {saved && <P muted>Saved.</P>}
      <Button title="Save" onPress={save} loading={busy} />
      <Button title="Back" onPress={() => router.back()} variant="ghost" />
    </Screen>
  );
}
