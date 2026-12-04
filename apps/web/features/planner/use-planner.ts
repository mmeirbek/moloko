"use client";

import type { PlannerBlock, PlannerBlockUpdate, PlannerDays, PlannerNoteIn } from "@moloko/shared-types";
import { useMutation, useQueryClient, type QueryKey } from "@tanstack/react-query";

import { checkHabit, deleteBlock, plannerKeys, putNote, updateBlock } from "@/lib/api/planner";

/** Change the cached week in place (optimistic), then let the server's answer win. */
function useOptimistic<V>(key: QueryKey, apply: (data: PlannerDays, vars: V) => PlannerDays, run: (vars: V) => Promise<unknown>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onMutate: async (vars: V) => {
      await queryClient.cancelQueries({ queryKey: key });
      const before = queryClient.getQueryData<PlannerDays>(key);
      if (before) queryClient.setQueryData(key, apply(before, vars));
      return { before };
    },
    onError: (_e, _v, ctx) => {
      if (ctx?.before) queryClient.setQueryData(key, ctx.before);
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: plannerKeys.all }),
  });
}

const mapBlocks = (data: PlannerDays, fn: (b: PlannerBlock) => PlannerBlock | null): PlannerDays => ({
  ...data,
  days: data.days.map((d) => ({
    ...d,
    blocks: d.blocks.flatMap((b) => {
      const next = fn(b);
      return next ? [next] : [];
    }),
  })),
});

export function useUpdateBlock(key: QueryKey) {
  return useOptimistic<{ id: string; body: PlannerBlockUpdate }>(
    key,
    (data, { id, body }) =>
      mapBlocks(data, (b) =>
        b.id === id
          ? {
              ...b,
              ...Object.fromEntries(Object.entries(body).filter(([, v]) => v !== undefined && v !== null)),
            }
          : b,
      ),
    ({ id, body }) => updateBlock(id, body),
  );
}

export function useDeleteBlock(key: QueryKey) {
  return useOptimistic<PlannerBlock>(
    key,
    (data, block) => mapBlocks(data, (b) => (b.id !== block.id ? b : block.routine_id ? { ...b, status: "skipped" } : null)),
    (block) => deleteBlock(block.id),
  );
}

export function useCheckHabit(key: QueryKey) {
  return useOptimistic<{ habit: string; day: string; count: number }>(
    key,
    (data, { habit, day, count }) => ({
      ...data,
      days: data.days.map((d) =>
        d.day !== day ? d : { ...d, habits: d.habits.map((h) => (h.habit_id === habit ? { ...h, count } : h)) },
      ),
    }),
    ({ habit, day, count }) => checkHabit(habit, day, count),
  );
}

export function usePutNote(key: QueryKey) {
  return useOptimistic<{ day: string; body: PlannerNoteIn }>(
    key,
    (data, { day, body }) => ({
      ...data,
      days: data.days.map((d) => (d.day !== day ? d : { ...d, note: { ...d.note, ...body } as typeof d.note })),
    }),
    ({ day, body }) => putNote(day, body),
  );
}
