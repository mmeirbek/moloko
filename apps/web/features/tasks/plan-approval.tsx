"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useId, useState } from "react";

import { Check } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useErrorMessage } from "@/features/auth/use-error-message";
import { taskKeys } from "@/lib/api/agents";
import { approvePlan, rejectPlan } from "@/lib/api/coding";

/** Sprint 18: a coding plan (its spec is in the plan step above) waits for the owner's yes. */
export function PlanApproval({ taskId }: { taskId: string }) {
  const t = useTranslations("tasks.planApproval");
  const toMessage = useErrorMessage();
  const queryClient = useQueryClient();
  const uid = useId();
  const [rejecting, setRejecting] = useState(false);
  const [feedback, setFeedback] = useState("");
  const refresh = () => void queryClient.invalidateQueries({ queryKey: taskKeys.all });
  const approve = useMutation({ mutationFn: () => approvePlan(taskId), onSuccess: refresh });
  const reject = useMutation({ mutationFn: () => rejectPlan(taskId, feedback.trim()), onSuccess: refresh });
  const error = approve.error ?? reject.error;
  return (
    <section role="alert" className="flex flex-col gap-2 rounded-xl border border-sky/50 bg-sky/10 p-4 text-sm" data-testid="plan-approval">
      <p className="font-medium">{t("title")}</p>
      <p className="text-muted-foreground">{t("hint")}</p>
      {rejecting && (
        <>
          <label htmlFor={`${uid}-fb`} className="text-xs">
            {t("feedback")}
          </label>
          <textarea
            id={`${uid}-fb`}
            rows={3}
            value={feedback}
            onChange={(e) => setFeedback(e.target.value)}
            className="bg-background px-3 py-2 pixel-frame pixel-sunken"
          />
        </>
      )}
      <div className="flex flex-wrap gap-2">
        {!rejecting ? (
          <>
            <Button disabled={approve.isPending} onClick={() => approve.mutate()}>
              <Check /> {t("approve")}
            </Button>
            <Button variant="outline" onClick={() => setRejecting(true)}>
              {t("reject")}
            </Button>
          </>
        ) : (
          <>
            <Button disabled={reject.isPending} onClick={() => reject.mutate()}>
              {t("sendBack")}
            </Button>
            <Button variant="ghost" onClick={() => setRejecting(false)}>
              {t("cancel")}
            </Button>
          </>
        )}
      </div>
      {error && (
        <p role="alert" className="text-destructive">
          {toMessage(error).message}
        </p>
      )}
    </section>
  );
}
