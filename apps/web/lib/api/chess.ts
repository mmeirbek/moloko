import type {
  ChessAccountOut,
  ChessAccountsIn,
  ChessGameDetail,
  ChessGameOut,
  ChessOverviewOut,
  ChessSyncOut,
} from "@moloko/shared-types";

import { api } from "./client";

export const chessKeys = {
  all: ["chess"] as const,
  overview: ["chess", "overview"] as const,
  games: (filter: ChessGameFilter) => ["chess", "games", filter] as const,
  game: (id: string) => ["chess", "game", id] as const,
};

export interface ChessGameFilter {
  speed?: string;
  result?: "win" | "loss" | "draw";
}

export const getChess = (signal?: AbortSignal) => api.request<ChessOverviewOut>("/chess", { signal });
export const setChessAccounts = (body: ChessAccountsIn) =>
  api.request<ChessAccountOut[]>("/chess/accounts", { method: "PUT", body });
export const syncChess = () => api.request<ChessSyncOut>("/chess/sync", { method: "POST" });

export function listChessGames(filter: ChessGameFilter, signal?: AbortSignal) {
  const params = new URLSearchParams();
  if (filter.speed) params.set("speed", filter.speed);
  if (filter.result) params.set("result", filter.result);
  params.set("limit", "100");
  return api.request<ChessGameOut[]>(`/chess/games?${params}`, { signal });
}

export const getChessGame = (id: string, signal?: AbortSignal) =>
  api.request<ChessGameDetail>(`/chess/games/${id}`, { signal });
export const reanalyseChessGame = (id: string) =>
  api.request<ChessGameOut>(`/chess/games/${id}/reanalyse`, { method: "POST" });
