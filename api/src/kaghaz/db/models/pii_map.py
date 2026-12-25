"""What the placeholders in a masked document stand for, encrypted."""

import uuid

from sqlalchemy import ForeignKey, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from kaghaz.db.base import Base, UUIDPrimaryKey


class PiiMap(UUIDPrimaryKey, Base):
    """One placeholder of one document. Decrypted only for the tenant that owns the document."""

    __tablename__ = "pii_maps"
    __table_args__ = (UniqueConstraint("document_id", "placeholder"),)

    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    placeholder: Mapped[str] = mapped_column(String(40))
    value_encrypted: Mapped[bytes] = mapped_column(LargeBinary)
