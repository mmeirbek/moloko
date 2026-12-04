import type {
  VideoAssetOut,
  VideoPostCreate,
  VideoPostOut,
  VideoProjectCreate,
  VideoProjectOut,
  VideoProjectSummary,
  VideoProjectUpdate,
  VideoRenderOut,
  VideoStockItem,
  VideoStockPick,
  VideoStudioStatus,
} from "@moloko/shared-types";

import { api, type UploadOptions } from "./client";
import { API_BASE } from "./config";

export type MediaKind = "voice" | "clip" | "image";

export const videoKeys = {
  all: ["videos"] as const,
  status: ["videos", "status"] as const,
  lists: ["videos", "list"] as const,
  projects: ["videos", "project"] as const,
  list: (archived: boolean) => ["videos", "list", archived] as const,
  project: (id: string) => ["videos", "project", id] as const,
  stock: (q: string) => ["videos", "stock", q] as const,
  /** the mutation key of "moloko writes the script", so the studio's stages can show it */
  write: (id: string) => ["videos", "write", id] as const,
};

export const getStudioStatus = (signal?: AbortSignal) =>
  api.request<VideoStudioStatus>("/videos/status", { signal });
export const listVideoProjects = (archived: boolean, signal?: AbortSignal) =>
  api.request<VideoProjectSummary[]>(`/videos/projects${archived ? "?archived=true" : ""}`, { signal });
export const createVideoProject = (body: VideoProjectCreate) =>
  api.request<VideoProjectOut>("/videos/projects", { method: "POST", body });
export const getVideoProject = (id: string, signal?: AbortSignal) =>
  api.request<VideoProjectOut>(`/videos/projects/${id}`, { signal });
export const updateVideoProject = (id: string, body: VideoProjectUpdate) =>
  api.request<VideoProjectOut>(`/videos/projects/${id}`, { method: "PATCH", body });
export const deleteVideoProject = (id: string) => api.request<void>(`/videos/projects/${id}`, { method: "DELETE" });
/** moloko writes the hook and scenes from the idea (one priced model call, up to a minute). */
export const writeVideoScript = (id: string) =>
  api.request<VideoProjectOut>(`/videos/projects/${id}/script`, { method: "POST" });
export const startVideoRender = (id: string) =>
  api.request<VideoRenderOut>(`/videos/projects/${id}/render`, { method: "POST" });
export const cancelVideoRender = (renderId: string) =>
  api.request<VideoRenderOut>(`/videos/renders/${renderId}/cancel`, { method: "POST" });
export const deleteVideoAsset = (assetId: string) =>
  api.request<void>(`/videos/assets/${assetId}`, { method: "DELETE" });
export const addVideoPost = (id: string, body: VideoPostCreate) =>
  api.request<VideoPostOut>(`/videos/projects/${id}/posts`, { method: "POST", body });
export const deleteVideoPost = (postId: string) => api.request<void>(`/videos/posts/${postId}`, { method: "DELETE" });
export const searchStock = (q: string, signal?: AbortSignal) =>
  api.request<VideoStockItem[]>(`/videos/stock/search?q=${encodeURIComponent(q)}`, { signal });
export const addStockClip = (id: string, body: VideoStockPick) =>
  api.request<VideoAssetOut>(`/videos/projects/${id}/stock`, { method: "POST", body });

/** A recording, clip or picture from the phone; streamed to the server's media volume. */
export function uploadVideoMedia(
  id: string,
  kind: MediaKind,
  file: Blob,
  filename: string,
  opts: UploadOptions = {},
): Promise<VideoAssetOut> {
  const form = new FormData();
  form.append("file", file, filename);
  return api.upload<VideoAssetOut>(`/videos/projects/${id}/assets?kind=${kind}`, form, opts);
}

/** Where a media file plays (same origin, the cookie authorises it; Range for Safari). */
export const mediaUrl = (assetId: string, download = false) =>
  `${API_BASE}/videos/media/${assetId}${download ? "?download=true" : ""}`;

/** The finished MP4 as a blob, for the iOS share sheet (navigator.share needs a File). */
export async function fetchMediaBlob(assetId: string, signal?: AbortSignal): Promise<Blob> {
  const response = await api.request<Response>(`/videos/media/${assetId}`, { raw: true, signal });
  return response.blob();
}
