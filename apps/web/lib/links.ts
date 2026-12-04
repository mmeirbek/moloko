/**
 * Where a chat or a task opens. One place, so the task page can move (the chat view is to
 * take over tasks) without hunting links through the app. New links go through here.
 */
export const chatHref = (id: string) => `/chat/${id}`;
export const taskHref = (id: string) => `/tasks/${id}`;
