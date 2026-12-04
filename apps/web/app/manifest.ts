import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "moloko",
    short_name: "moloko",
    description: "moloko — личный помощник",
    start_url: "/chat",
    scope: "/",
    display: "standalone",
    // The light page's background (app/layout.tsx viewport): no band of another colour at the top.
    background_color: "#faf9f7",
    theme_color: "#faf9f7",
    lang: "ru",
    // Android: "Share" → moloko opens a new chat with the shared text (features/chat/shared-draft.ts).
    share_target: {
      action: "/chat/new",
      method: "GET",
      params: { title: "title", text: "text", url: "url" },
    },
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
