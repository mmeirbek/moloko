/** What goes to the agent's model as a picture (an iPhone photo arrives as its JPEG copy). */
const PICTURES = new Set(["image/png", "image/jpeg", "image/gif", "image/webp"]);

export type TaskMessage = { body: string; pictures: string[] };

/**
 * A message to a task with the files sent to its folder: the text names them (the owner sees
 * that in the task's chat, the agent reads where they are) and the photos among them go to the
 * agent's model as pictures.
 */
export function withTaskFiles(body: string, files: { path: string; content_type: string }[], note: (paths: string) => string): TaskMessage {
  const pictures = files.filter((f) => PICTURES.has(f.content_type)).map((f) => f.path);
  if (files.length === 0) return { body, pictures };
  const filesNote = note(files.map((f) => f.path).join(", "));
  return { body: body ? `${body}\n\n${filesNote}` : filesNote, pictures };
}
