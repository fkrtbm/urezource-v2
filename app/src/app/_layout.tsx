import React, { useEffect } from "react";
import { Stack, useRouter } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { ActivityIndicator } from "react-native";
import { AuthProvider, useAuth } from "@/lib/auth";
import { appPath } from "@/lib/links";
import { startPush } from "@/lib/push";
import { Center } from "@/components/ui";
import { colors } from "@/theme";

const detailOptions = { headerShown: true, title: "", headerStyle: { backgroundColor: colors.bg }, headerTintColor: colors.text };
const titled = (title: string) => ({ ...detailOptions, title });

function Gate() {
  const { user, loading, needsVerification } = useAuth();
  const router = useRouter();
  const ready = !!user && !needsVerification;

  useEffect(() => {
    if (!ready) return;
    return startPush((link) => {
      const path = appPath(link);
      if (path) router.push(path as any);
    });
  }, [ready, router]);

  if (loading) return <Center><ActivityIndicator color={colors.accent} /></Center>;
  const signedIn = !!user;
  return (
    <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.bg } }}>
      <Stack.Screen name="reset-password" />
      <Stack.Screen name="terms" options={titled("Terms of Use")} />
      <Stack.Screen name="privacy" options={titled("Privacy Policy")} />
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
        <Stack.Screen name="listing/edit/[id]" options={titled("Edit listing")} />
        <Stack.Screen name="booking/[id]" options={detailOptions} />
        <Stack.Screen name="conversation/[id]" options={detailOptions} />
        <Stack.Screen name="user/[id]" options={detailOptions} />
        <Stack.Screen name="guide/new" options={detailOptions} />
        <Stack.Screen name="guide/[id]" options={detailOptions} />
        <Stack.Screen name="guide/edit/[id]" options={titled("Edit guide")} />
        <Stack.Screen name="my-guides" options={titled("My guides")} />
        <Stack.Screen name="my-listings" options={titled("My listings")} />
        <Stack.Screen name="pro" options={titled("uRezource Pro")} />
        <Stack.Screen name="favorites" options={titled("Favorites")} />
        <Stack.Screen name="earnings" options={titled("Earnings")} />
        <Stack.Screen name="edit-profile" options={titled("Edit profile")} />
        <Stack.Screen name="blocked-users" options={titled("Blocked users")} />
        <Stack.Screen name="admin/index" options={titled("Admin")} />
        <Stack.Screen name="admin/reports" options={titled("Reports")} />
        <Stack.Screen name="admin/schools" options={titled("School verification")} />
        <Stack.Screen name="admin/disputes" options={titled("Disputes")} />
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
