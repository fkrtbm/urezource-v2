import { Platform } from "react-native";
import * as Notifications from "expo-notifications";
import Constants from "expo-constants";
import { api } from "./api";

let lastToken: string | null = null;

Notifications.setNotificationHandler({
  handleNotification: async () =>
    ({ shouldShowAlert: true, shouldShowBanner: true, shouldShowList: true, shouldPlaySound: false, shouldSetBadge: false }) as any,
});

async function register(): Promise<void> {
  if (Platform.OS === "android") {
    await Notifications.setNotificationChannelAsync("default", { name: "default", importance: Notifications.AndroidImportance.DEFAULT });
  }
  let { status } = await Notifications.getPermissionsAsync();
  if (status !== "granted") status = (await Notifications.requestPermissionsAsync()).status;
  if (status !== "granted") return;
  const projectId = (Constants.expoConfig?.extra as any)?.eas?.projectId ?? (Constants as any).easConfig?.projectId;
  const token = await Notifications.getExpoPushTokenAsync(projectId ? { projectId } : undefined);
  lastToken = token.data;
  await api("/push/register", { body: { token: token.data } });
}

/** Asks for permission, registers this phone for push, and calls onLink when a notification is tapped. */
export function startPush(onLink: (link: string) => void): () => void {
  register().catch(() => {});
  const sub = Notifications.addNotificationResponseReceivedListener((resp) => {
    const link = (resp.notification.request.content.data as any)?.link;
    if (typeof link === "string") onLink(link);
  });
  return () => sub.remove();
}

/** Stops this phone receiving the signed-out user's notifications. */
export async function unregisterPush(): Promise<void> {
  if (!lastToken) return;
  const token = lastToken;
  lastToken = null;
  await api("/push/unregister", { body: { token } });
}
