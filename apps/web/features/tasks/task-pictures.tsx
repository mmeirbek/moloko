"use client";

import { useQuery } from "@tanstack/react-query";
import { useCallback, type ReactNode } from "react";

import { WorkspacePictureContext } from "@/features/chat/markdown";
import { taskWorkspace, toolingKeys, workspaceRawUrl } from "@/lib/api/tooling";

/** Lets an agent's answer show pictures from its task's folder (`![chart](out/chart.png)`). */
export function TaskPictures({
  taskId,
  status,
  children,
}: {
  taskId: string;
  status: string;
  children: ReactNode;
}) {
  const workspace = useQuery({
    queryKey: [...toolingKeys.taskWorkspace(taskId), status],
    queryFn: ({ signal }) => taskWorkspace(taskId, signal),
  });
  const id = workspace.data?.id;
  const url = useCallback(
    (path: string) => workspaceRawUrl(id ?? "", path),
    [id],
  );
  return (
    <WorkspacePictureContext.Provider value={id ? url : null}>
      {children}
    </WorkspacePictureContext.Provider>
  );
}
