import * as ImagePicker from "expo-image-picker";
import { api } from "./api";

const ALLOWED = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 8 * 1024 * 1024;

/** Lets the user pick photos, uploads each straight to storage, and returns their public URLs. */
export async function pickAndUploadPhotos(max: number): Promise<string[]> {
  if (max <= 0) return [];
  const res = await ImagePicker.launchImageLibraryAsync({
    mediaTypes: ["images"],
    allowsMultipleSelection: true,
    selectionLimit: max,
    quality: 0.7,
  });
  if (res.canceled) return [];

  const urls: string[] = [];
  for (const asset of res.assets.slice(0, max)) {
    const type = asset.mimeType ?? "image/jpeg";
    if (!ALLOWED.includes(type)) throw new Error("Please choose JPEG, PNG or WebP photos.");
    const blob = await (await fetch(asset.uri)).blob();
    if (blob.size > MAX_BYTES) throw new Error("Each photo must be under 8 MB.");
    const signed = await api<{ upload_url: string; public_url: string }>("/uploads/photo-url", {
      body: { content_type: type, size_bytes: blob.size },
    });
    const put = await fetch(signed.upload_url, { method: "PUT", headers: { "Content-Type": type }, body: blob });
    if (!put.ok) throw new Error("A photo didn't upload. Please try again.");
    urls.push(signed.public_url);
  }
  return urls;
}
