import React, { useState } from "react";
import { useRouter } from "expo-router";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { User } from "@/lib/types";
import { Button, ErrorText, Field, H1, P, Screen } from "@/components/ui";

type Sign = "open" | "closed" | "off";

function cleanWebsite(raw: string): string | null {
  const w = raw.trim();
  if (!w) return "";
  const withScheme = /^https?:\/\//i.test(w) ? w : `https://${w}`;
  return /^https?:\/\/[^\s.\/]+\.[^\s]+$/i.test(withScheme) ? withScheme.slice(0, 200) : null;
}

export default function EditProfile() {
  const router = useRouter();
  const { user, setUser } = useAuth();
  const ext = user as (User & { order_status?: string | null; website?: string; auto_greeting?: string }) | null;
  const [name, setName] = useState(user?.display_name ?? "");
  const [offer, setOffer] = useState(user?.offer ?? "");
  const [bio, setBio] = useState(user?.bio ?? "");
  const [skills, setSkills] = useState((user?.skills ?? []).join(", "));
  const [website, setWebsite] = useState(ext?.website ?? "");
  const [greeting, setGreeting] = useState(ext?.auto_greeting ?? "");
  const [sign, setSign] = useState<Sign>(ext?.order_status === "open" || ext?.order_status === "closed" ? ext.order_status : "off");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  async function save() {
    setError("");
    setSaved(false);
    const site = cleanWebsite(website);
    if (site === null) {
      setError("Enter a valid website address, like example.com");
      return;
    }
    setBusy(true);
    try {
      if (greeting.trim() !== (ext?.auto_greeting ?? "").trim()) {
        await api("/me/greeting", { method: "PUT", body: { text: greeting.trim() } });
      }
      const body: Record<string, unknown> = {
        offer: offer.trim(),
        bio: bio.trim(),
        skills: skills.split(",").map((s) => s.trim()).filter(Boolean).slice(0, 5),
        website: site,
        order_status: sign,
      };
      if (name.trim() && name.trim() !== user?.display_name) body.display_name = name.trim();
      setUser(await api<User>("/auth/me", { method: "PATCH", body }));
      setWebsite(site);
      setSaved(true);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen scroll>
      <H1>Edit profile</H1>
      <Field label="Display name" value={name} onChangeText={setName} maxLength={60} />
      <P muted>You can change your display name once every 30 days.</P>
      <Field label="What you offer" value={offer} onChangeText={setOffer} maxLength={200} />
      <Field label="About you" value={bio} onChangeText={setBio} multiline maxLength={500} style={{ minHeight: 100, textAlignVertical: "top" }} />
      <Field label="Skills (up to 5, comma separated)" value={skills} onChangeText={setSkills} autoCapitalize="none" />
      <Field label="Business website (optional)" value={website} onChangeText={setWebsite} autoCapitalize="none" keyboardType="url" maxLength={200} />
      <Field label="Automatic greeting (optional)" value={greeting} onChangeText={setGreeting} multiline maxLength={300} style={{ minHeight: 80, textAlignVertical: "top" }} />
      <P muted>Sent once, the first time someone messages you, and marked as an automatic greeting. Leave it empty to turn it off. Keep phone numbers, emails and outside payment apps out of it.</P>
      <P muted>Open / Closed sign</P>
      <P muted>Optional. Shows on your profile so students can see if you're taking orders right now. It's a label only: people can still send requests.</P>
      <Button title="Open" onPress={() => setSign("open")} variant={sign === "open" ? "primary" : "ghost"} />
      <Button title="Closed" onPress={() => setSign("closed")} variant={sign === "closed" ? "primary" : "ghost"} />
      <Button title="No sign" onPress={() => setSign("off")} variant={sign === "off" ? "primary" : "ghost"} />
      <ErrorText>{error}</ErrorText>
      {saved && <P muted>Saved.</P>}
      <Button title="Save" onPress={save} loading={busy} />
      <Button title="Back" onPress={() => router.back()} variant="ghost" />
    </Screen>
  );
}
