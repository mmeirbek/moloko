/**
 * Where a task opens. A task is shown in the chat's own view at `/tasks/{id}` (#130): the same
 * header, conversation and message box as `/chat/{id}`, with the task's panel on the right.
 * Notifications, Telegram, the agents chip and approvals link here too; keep every task link going
 * through this helper so a later change of the address is one edit.
 */
export function taskHref(task: { id: string } | string): string {
  return `/tasks/${typeof task === "string" ? task : task.id}`;
}
