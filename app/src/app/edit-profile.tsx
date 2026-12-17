import React, { useState } from "react";
import { useRouter } from "expo-router";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { User } from "@/lib/types";
import { Button, ErrorText, Field, H1, P, Screen } from "@/components/ui";

export default function EditProfile() {
  const router = useRouter();
  const { user, setUser } = useAuth();
  const [name, setName] = useState(user?.display_name ?? "");
  const [offer, setOffer] = useState(user?.offer ?? "");
  const [bio, setBio] = useState(user?.bio ?? "");
  const [skills, setSkills] = useState((user?.skills ?? []).join(", "));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  async function save() {
    setError("");
    setSaved(false);
    setBusy(true);
    try {
      const body: Record<string, unknown> = {
        offer: offer.trim(),
        bio: bio.trim(),
        skills: skills.split(",").map((s) => s.trim()).filter(Boolean).slice(0, 5),
      };
      if (name.trim() && name.trim() !== user?.display_name) body.display_name = name.trim();
      setUser(await api<User>("/auth/me", { method: "PATCH", body }));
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
      <ErrorText>{error}</ErrorText>
      {saved && <P muted>Saved.</P>}
      <Button title="Save" onPress={save} loading={busy} />
      <Button title="Back" onPress={() => router.back()} variant="ghost" />
    </Screen>
  );
}
