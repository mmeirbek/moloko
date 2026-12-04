import { ChatScreen } from "@/features/chat/chat-frame";
import { TaskChat } from "@/features/tasks/task-chat";

/** A task opens as a chat: the same screen, conversation and message box as /chat/{id}. */
export default async function TaskPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <ChatScreen>
      <TaskChat key={id} taskId={id} />
    </ChatScreen>
  );
}
