"""ORM models. Import every model here so Alembic sees the full metadata."""

from app.models.agent import Agent, AgentRun, AgentTurn, SavedAgentTemplate
from app.models.agent_message import AgentMessage
from app.models.artifact import Artifact, ArtifactVersion
from app.models.audit_log import AuditLog
from app.models.base import Base
from app.models.chat import Attachment, Conversation, Message
from app.models.checkpoint import WorkspaceCheckpoint
from app.models.chess import ChessAccount, ChessGame, ChessMistake
from app.models.chess_coach import ChessCoachPrefs, ChessCoachSession, ChessLessonProgress
from app.models.episode import Episode
from app.models.event import AgentEvent, OutboxItem
from app.models.help import HelpPreference, MessageFeedback
from app.models.ide import AccessToken, Skill
from app.models.memory import Memory, MemoryOp, MemoryRevision
from app.models.passkey import WebAuthnCredential
from app.models.persona import Persona
from app.models.planner import DayBlock, DayNote, DayRoutine, Habit, HabitCheck
from app.models.profile import ProfileBlock, ProfileBlockRevision
from app.models.project import Project
from app.models.provider import ModelConfig, Provider
from app.models.schedule import Schedule
from app.models.search import SearchChunk
from app.models.session import Session
from app.models.sleep import MemorySleepRun, Observation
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
from app.models.video import MediaAsset, VideoPost, VideoProject, VideoRender

__all__ = [
    "AccessToken",
    "Agent",
    "AgentEvent",
    "AgentMessage",
    "AgentRun",
    "AgentTurn",
    "Approval",
    "Artifact",
    "ArtifactVersion",
    "Attachment",
    "AuditLog",
    "Base",
    "ChessAccount",
    "ChessCoachPrefs",
    "ChessCoachSession",
    "ChessGame",
    "ChessLessonProgress",
    "ChessMistake",
    "Conversation",
    "DayBlock",
    "DayNote",
    "DayRoutine",
    "Episode",
    "Habit",
    "HabitCheck",
    "HelpPreference",
    "IdempotencyKey",
    "Integration",
    "McpServer",
    "MediaAsset",
    "Memory",
    "MemoryOp",
    "MemoryRevision",
    "MemorySleepRun",
    "Message",
    "MessageFeedback",
    "ModelConfig",
    "Observation",
    "OutboxItem",
    "Persona",
    "ProfileBlock",
    "ProfileBlockRevision",
    "Project",
    "Provider",
    "PushSubscription",
    "SavedAgentTemplate",
    "Schedule",
    "SearchChunk",
    "Session",
    "Skill",
    "SystemSetting",
    "Task",
    "Tool",
    "ToolCall",
    "UsageRecord",
    "User",
    "VideoPost",
    "VideoProject",
    "VideoRender",
    "WebAuthnCredential",
    "Workspace",
    "WorkspaceCheckpoint",
    "WorkspaceFile",
]
