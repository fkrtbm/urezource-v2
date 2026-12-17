import React, { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { ActivityIndicator, FlatList, Text, View } from "react-native";
import { api } from "@/lib/api";
import type { Listing } from "@/lib/types";
import type { Guide } from "@/lib/guides";
import { money } from "@/lib/format";
import { Card, Chip, ErrorText, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

type Seller = { id: string; display_name: string; institution_name?: string | null };
type Tab = "listings" | "sellers" | "guides";

export default function Favorites() {
  const router = useRouter();
  const [tab, setTab] = useState<Tab>("listings");
  const [listings, setListings] = useState<Listing[] | null>(null);
  const [sellers, setSellers] = useState<Seller[] | null>(null);
  const [guides, setGuides] = useState<Guide[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<Listing[]>("/favorites").then(setListings).catch((e) => { setError(e.message); setListings([]); });
    api<Seller[]>("/favorite-sellers").then(setSellers).catch(() => setSellers([]));
    api<{ guides: Guide[] }>("/guides/bookmarks").then((r) => setGuides(r.guides)).catch(() => setGuides([]));
  }, []);
  useFocusEffect(load);

  const loading = listings === null || sellers === null || guides === null;
  return (
    <Screen>
      <View style={{ flexDirection: "row", paddingTop: 12, marginBottom: 8 }}>
        <Chip label="Listings" active={tab === "listings"} onPress={() => setTab("listings")} />
        <Chip label="Sellers" active={tab === "sellers"} onPress={() => setTab("sellers")} />
        <Chip label="Guides" active={tab === "guides"} onPress={() => setTab("guides")} />
      </View>
      <ErrorText>{error}</ErrorText>
      {loading ? (
        <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />
      ) : tab === "listings" ? (
        <FlatList
          data={listings}
          keyExtractor={(l) => l.id}
          ListEmptyComponent={<P muted>Tap Save on a listing to keep it here.</P>}
          renderItem={({ item }) => (
            <Card onPress={() => router.push({ pathname: "/listing/[id]", params: { id: item.id } })}>
              <Text style={{ color: colors.text, fontSize: 16, fontWeight: "700" }}>{item.title}</Text>
              <Text style={{ color: colors.muted, marginTop: 2 }}>{item.provider_name}</Text>
              <Text style={{ color: colors.accent, fontWeight: "800", marginTop: 6 }}>{money(item.price_cents)}</Text>
            </Card>
          )}
        />
      ) : tab === "sellers" ? (
        <FlatList
          data={sellers}
          keyExtractor={(s) => s.id}
          ListEmptyComponent={<P muted>Favorite a seller from their profile. Their listings then show up higher in Browse.</P>}
          renderItem={({ item }) => (
            <Card onPress={() => router.push({ pathname: "/user/[id]", params: { id: item.id } })}>
              <Text style={{ color: colors.text, fontSize: 16, fontWeight: "700" }}>{item.display_name}</Text>
              {item.institution_name ? <Text style={{ color: colors.muted, marginTop: 2 }}>{item.institution_name}</Text> : null}
            </Card>
          )}
        />
      ) : (
        <FlatList
          data={guides}
          keyExtractor={(g) => g.id}
          ListEmptyComponent={<P muted>Guides you save appear here.</P>}
          renderItem={({ item }) => (
            <Card onPress={() => router.push({ pathname: "/guide/[id]", params: { id: item.id } })}>
              <Text style={{ color: colors.text, fontSize: 16, fontWeight: "700" }}>{item.title}</Text>
              <Text style={{ color: colors.muted, marginTop: 2 }}>{item.author_name}</Text>
            </Card>
          )}
        />
      )}
    </Screen>
  );
}
