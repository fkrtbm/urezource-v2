import React, { useEffect, useState } from "react";
import { useLocalSearchParams, useRouter } from "expo-router";
import { ActivityIndicator, Linking, Text, View } from "react-native";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Listing, Review } from "@/lib/types";
import type { Guide } from "@/lib/guides";
import { money } from "@/lib/format";
import { ReportBlock } from "@/components/ReportBlock";
import { Stars } from "@/components/Stars";
import { OpenClosedSign } from "@/components/OpenClosedSign";
import { Badge, Button, Card, ErrorText, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

type Profile = {
  id: string;
  display_name: string;
  bio?: string;
  offer?: string;
  skills?: string[];
  website?: string;
  order_status?: string | null;
  institution_name?: string | null;
  verified_school?: boolean;
  is_pro?: boolean;
  rating_avg: number;
  rating_count: number;
  favorited: boolean;
  listings: Listing[];
  guides: Guide[];
};

type PublicReview = Review & { kind?: "seller" | "customer" };

export default function UserProfile() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const [p, setP] = useState<Profile | null>(null);
  const [reviews, setReviews] = useState<PublicReview[]>([]);
  const [fav, setFav] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Profile>(`/users/${id}`).then((x) => { setP(x); setFav(x.favorited); }).catch((e) => setError(e.message));
    api<PublicReview[]>(`/users/${id}/reviews`).then(setReviews).catch(() => {});
  }, [id]);

  async function toggleFavorite() {
    setError("");
    try {
      const r = await api<{ favorited: boolean }>(`/favorite-sellers/${id}`, { method: "POST", body: {} });
      setFav(r.favorited);
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function message() {
    setError("");
    try {
      const c = await api<{ id: string }>("/conversations", { body: { recipient_id: id } });
      router.push({ pathname: "/conversation/[id]", params: { id: c.id } });
    } catch (e: any) {
      setError(e.message);
    }
  }

  if (!p) return <Screen>{error ? <ErrorText>{error}</ErrorText> : <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />}</Screen>;

  const mine = user?.id === p.id;
  const site = p.website && /^https?:\/\//i.test(p.website) ? p.website : null;
  return (
    <Screen scroll>
      <View style={{ flexDirection: "row", marginBottom: 8 }}>
        {p.verified_school && <Badge label="Verified student" />}
        {p.is_pro && <Badge label="Pro" />}
      </View>
      <H1>{p.display_name}</H1>
      <OpenClosedSign status={p.order_status} />
      {p.institution_name ? <Text style={{ color: colors.muted, marginBottom: 4 }}>{p.institution_name}</Text> : null}
      <Stars avg={p.rating_avg} count={p.rating_count} />
      {p.offer ? <P>{p.offer}</P> : null}
      {p.bio ? <P muted>{p.bio}</P> : null}
      {!!p.skills?.length && <P muted>Skills: {p.skills.join(", ")}</P>}
      {site ? <Button title="Visit website" onPress={() => Linking.openURL(site)} variant="ghost" /> : null}

      <ErrorText>{error}</ErrorText>
      {mine ? (
        <Button title="Edit profile" onPress={() => router.push("/edit-profile")} variant="ghost" />
      ) : (
        <>
          <Button title="Message" onPress={message} />
          <Button title={fav ? "Favorited" : "Favorite this seller"} onPress={toggleFavorite} variant="ghost" />
        </>
      )}

      {!!p.listings.length && <H1>Listings</H1>}
      {p.listings.map((l) => (
        <Card key={l.id} onPress={() => router.push({ pathname: "/listing/[id]", params: { id: l.id } })}>
          <Text style={{ color: colors.text, fontSize: 16, fontWeight: "700" }}>{l.title}</Text>
          <Text style={{ color: colors.accent, fontWeight: "800", marginTop: 4 }}>
            {money(l.price_cents)}{l.listing_type === "rental" && l.price_cents > 0 ? " / day" : ""}
          </Text>
        </Card>
      ))}

      {!!p.guides.length && <H1>Guides</H1>}
      {p.guides.map((g) => (
        <Card key={g.id} onPress={() => router.push({ pathname: "/guide/[id]", params: { id: g.id } })}>
          <Text style={{ color: colors.text, fontSize: 16, fontWeight: "700" }}>{g.title}</Text>
          <Text style={{ color: colors.muted, marginTop: 4 }}>{g.paid ? money(g.price_cents) : "Free"}</Text>
        </Card>
      ))}

      <H1>Reviews</H1>
      {reviews.length === 0 && <P muted>No reviews yet.</P>}
      {reviews.map((r) => (
        <Card key={r.id}>
          <Text style={{ color: colors.text, fontWeight: "700" }}>{"\u2605".repeat(r.rating)}{"\u2606".repeat(5 - r.rating)}  {r.reviewer_name}</Text>
          {r.comment ? <Text style={{ color: colors.text, marginTop: 4 }}>{r.comment}</Text> : null}
          {r.kind === "customer" ? <Text style={{ color: colors.muted, marginTop: 4, fontSize: 12 }}>Review from a seller about this person as a customer</Text> : null}
          {r.kind !== "customer" && r.listing_title ? <Text style={{ color: colors.muted, marginTop: 4, fontSize: 12 }}>{r.listing_title}</Text> : null}
        </Card>
      ))}

      {!mine && <ReportBlock targetType="user" targetId={p.id} subjectUserId={p.id} />}
    </Screen>
  );
}
