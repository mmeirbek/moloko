"""ORM models. Import every model here so Alembic sees the full metadata."""

from app.models.agent import Agent, AgentRun, SavedAgentTemplate
from app.models.agent_message import AgentMessage
from app.models.audit_log import AuditLog
from app.models.base import Base
from app.models.chat import Attachment, Conversation, Message
from app.models.event import AgentEvent
from app.models.ide import AccessToken, Skill
from app.models.learning import (
    LearningEvent,
    LearningProject,
    LearningTopic,
    NotificationLog,
    ProjectMilestone,
    ReviewCard,
    ReviewLog,
    StreakState,
    StudyPreferences,
    StudySession,
    WeeklyPlan,
)
from app.models.memory import Memory, MemoryRevision
from app.models.passkey import WebAuthnCredential
from app.models.persona import Persona
from app.models.profile import ProfileBlock, ProfileBlockRevision
from app.models.provider import ModelConfig, Provider
from app.models.schedule import Schedule
from app.models.search import SearchChunk
from app.models.session import Session
from app.models.system import IdempotencyKey, SystemSetting
from app.models.task import Task
from app.models.tooling import (
    Approval,
    Integration,
    McpServer,
    PushSubscription,
    Tool,
    ToolCall,
    Workspace,
    WorkspaceFile,
)
from app.models.usage import UsageRecord
from app.models.user import User

__all__ = [
    "AccessToken",
    "Agent",
    "AgentEvent",
    "AgentMessage",
    "AgentRun",
    "Approval",
    "Attachment",
    "AuditLog",
    "Base",
    "Conversation",
    "IdempotencyKey",
    "Integration",
    "LearningEvent",
    "LearningProject",
    "LearningTopic",
    "McpServer",
    "Memory",
    "MemoryRevision",
    "Message",
    "ModelConfig",
    "NotificationLog",
    "Persona",
    "ProfileBlock",
    "ProfileBlockRevision",
    "ProjectMilestone",
    "Provider",
    "PushSubscription",
    "ReviewCard",
    "ReviewLog",
    "SavedAgentTemplate",
    "Schedule",
    "SearchChunk",
    "Session",
    "Skill",
    "StreakState",
    "StudyPreferences",
    "StudySession",
    "SystemSetting",
    "Task",
    "Tool",
    "ToolCall",
    "UsageRecord",
    "User",
    "WebAuthnCredential",
    "WeeklyPlan",
    "Workspace",
    "WorkspaceFile",
]
