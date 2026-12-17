import React from "react";
import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { ActivityIndicator } from "react-native";
import { AuthProvider, useAuth } from "@/lib/auth";
import { Center } from "@/components/ui";
import { colors } from "@/theme";

const detailOptions = { headerShown: true, title: "", headerStyle: { backgroundColor: colors.bg }, headerTintColor: colors.text };

function Gate() {
  const { user, loading, needsVerification } = useAuth();
  if (loading) return <Center><ActivityIndicator color={colors.accent} /></Center>;
  const signedIn = !!user;
  return (
    <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.bg } }}>
      <Stack.Protected guard={!signedIn}>
        <Stack.Screen name="(auth)" />
      </Stack.Protected>
      <Stack.Protected guard={signedIn && needsVerification}>
        <Stack.Screen name="verify" />
      </Stack.Protected>
      <Stack.Protected guard={signedIn && !needsVerification}>
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="listing/new" options={detailOptions} />
        <Stack.Screen name="listing/[id]" options={detailOptions} />
        <Stack.Screen name="booking/[id]" options={detailOptions} />
        <Stack.Screen name="guide/new" options={detailOptions} />
        <Stack.Screen name="guide/[id]" options={detailOptions} />
        <Stack.Screen name="my-guides" options={{ ...detailOptions, title: "My guides" }} />
        <Stack.Screen name="pro" options={{ ...detailOptions, title: "uRezource Pro" }} />
        <Stack.Screen name="my-listings" options={{ ...detailOptions, title: "My listings" }} />
        <Stack.Screen name="blocked-users" options={{ ...detailOptions, title: "Blocked users" }} />
        <Stack.Screen name="admin/reports" options={{ ...detailOptions, title: "Reports" }} />
      </Stack.Protected>
    </Stack>
  );
}

export default function RootLayout() {
  return (
    <AuthProvider>
      <StatusBar style="light" />
      <Gate />
    </AuthProvider>
  );
}
