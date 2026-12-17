import { Platform } from "react-native";
import Purchases, { PURCHASE_TYPE } from "react-native-purchases";
import type { ProductKind } from "./purchases";

export type { ProductKind } from "./purchases";

const API_KEY = Platform.OS === "ios" ? process.env.EXPO_PUBLIC_REVENUECAT_IOS_KEY : process.env.EXPO_PUBLIC_REVENUECAT_ANDROID_KEY;

export const purchasesSupported = !!API_KEY;

let configured = false;

/** The RevenueCat user id is our own user id, so the server webhook can match purchases to accounts. */
export async function loginPurchases(userId: string): Promise<void> {
  if (!API_KEY) return;
  if (!configured) {
    Purchases.configure({ apiKey: API_KEY, appUserID: userId });
    configured = true;
  } else {
    await Purchases.logIn(userId);
  }
}

export async function logoutPurchases(): Promise<void> {
  if (!configured) return;
  try {
    await Purchases.logOut();
  } catch {
    // Already anonymous.
  }
}

async function find(productId: string, kind: ProductKind) {
  if (!configured) throw new Error("Purchases aren't set up yet.");
  const list = await Purchases.getProducts([productId], kind === "pro" ? PURCHASE_TYPE.SUBS : PURCHASE_TYPE.INAPP);
  if (!list.length) throw new Error("This item isn't available in the store yet.");
  return list[0];
}

/** Returns false if the user cancelled the store sheet. */
export async function buyProduct(productId: string, kind: ProductKind): Promise<boolean> {
  const product = await find(productId, kind);
  try {
    await Purchases.purchaseStoreProduct(product);
    return true;
  } catch (e: any) {
    if (e?.userCancelled) return false;
    throw new Error(e?.message ?? "The purchase didn't go through.");
  }
}

export async function productPrice(productId: string, kind: ProductKind): Promise<string | null> {
  try {
    return (await find(productId, kind)).priceString;
  } catch {
    return null;
  }
}

export async function restorePurchases(): Promise<void> {
  if (configured) await Purchases.restorePurchases();
}
