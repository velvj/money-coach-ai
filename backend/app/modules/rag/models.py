"""ai.knowledge_docs and ai.doc_chunks: the money guide for RAG (DB_DESIGN 4.3). No RLS (global)."""

import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import Computed, ForeignKey, LargeBinary, Text, Uuid, text
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, created_at, row_version, updated_at, user_fk, uuid_pk


class KnowledgeDoc(Base):
    __tablename__ = "knowledge_docs"
    __table_args__ = {"schema": "ai"}

    id: Mapped[uuid.UUID] = uuid_pk()
    slug: Mapped[str] = mapped_column(Text, unique=True)
    title: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(server_default=text("1"))
    source_key: Mapped[str] = mapped_column(Text)
    content_sha256: Mapped[bytes] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(Text, server_default=text("'indexing'"))
    failure_reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = user_fk(nullable=True, on_delete="SET NULL")
    row_version: Mapped[int] = row_version()
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class DocChunk(Base):
    __tablename__ = "doc_chunks"
    __table_args__ = {"schema": "ai"}

    id: Mapped[uuid.UUID] = uuid_pk()
    doc_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("ai.knowledge_docs.id", ondelete="CASCADE"))
    chunk_no: Mapped[int]
    section: Mapped[str] = mapped_column(Text, server_default=text("''"))
    content: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int]
    embedding: Mapped[list[float]] = mapped_column(Vector(768))
    tsv: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('english'::regconfig, ((COALESCE(section, ''::text) || ' '::text) || content))",
            persisted=True,
        ),
    )
