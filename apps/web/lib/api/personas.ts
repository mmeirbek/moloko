import type { PersonaCreate, PersonaOut, PersonaUpdate } from "@moloko/shared-types";

import { api } from "./client";

export const personaKeys = { all: ["personas"] as const };

export const listPersonas = (signal?: AbortSignal) => api.request<PersonaOut[]>("/personas", { signal });
export const createPersona = (body: PersonaCreate) => api.request<PersonaOut>("/personas", { method: "POST", body });
export const updatePersona = (id: string, body: PersonaUpdate) =>
  api.request<PersonaOut>(`/personas/${id}`, { method: "PATCH", body });
export const resetPersona = (id: string) => api.request<PersonaOut>(`/personas/${id}/reset`, { method: "POST" });
export const deletePersona = (id: string) => api.request<void>(`/personas/${id}`, { method: "DELETE" });
