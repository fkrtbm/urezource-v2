// Fallback used on the web and by TypeScript. iOS and Android load purchases.native.ts instead.
export type ProductKind = "guide" | "pro";

export const purchasesSupported = false;

export async function loginPurchases(_userId: string): Promise<void> {}
export async function logoutPurchases(): Promise<void> {}

export async function buyProduct(_productId: string, _kind: ProductKind): Promise<boolean> {
  throw new Error("Purchases are only available in the iOS and Android apps.");
}

export async function productPrice(_productId: string, _kind: ProductKind): Promise<string | null> {
  return null;
}

export async function restorePurchases(): Promise<void> {}
