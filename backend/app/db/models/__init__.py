"""Import toàn bộ ORM model để Alembic nhìn thấy trong Base.metadata."""

from app.db.models.user import User
from app.db.models.document import Document
from app.db.models.document_page import DocumentPage
from app.db.models.source_chunk import SourceChunk
from app.db.models.processing_job import ProcessingJob
from app.db.models.worker_heartbeat import WorkerHeartbeat
from app.db.models.provider_usage import AIProviderCall
from app.db.models.chunk_embedding import ChunkEmbedding

__all__ = ["User", "Document", "DocumentPage", "SourceChunk", "ProcessingJob", "ChunkEmbedding"]

from app.db.models.learning_artifact import LearningArtifact
from app.db.models.content_review import ContentReview

from app.db.models.quiz import QuizSession, QuizItem, QuizAnswer, LearnerMastery

from app.db.models.ai_v2 import DocumentAIState, KnowledgeUnitV2, EvidenceReferenceV2, AIJobV2, AIGenerationRunV2, AIQuizSubmissionV2
from app.db.models.community import CommunitySet, CommunityVote, CommunityStudy
