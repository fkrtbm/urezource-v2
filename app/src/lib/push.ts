// Fallback for the web. iOS and Android load push.native.ts instead.
export function startPush(_onLink: (link: string) => void): () => void {
  return () => {};
}

export async function unregisterPush(): Promise<void> {}
