
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


# Classe de base des modèles
class Base(DeclarativeBase):
    pass


# =====================================================
# 1. SOURCES
# =====================================================

class Source(Base):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    operator: Mapped[str] = mapped_column(String(30), nullable=False)
    source_name: Mapped[str] = mapped_column(String(150), nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("TRUE"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    collection_runs = relationship("CollectionRun", back_populates="source")
    observations = relationship("Observation", back_populates="source")
    offer_tracking = relationship(
        "OfferSourceTracking",
        back_populates="source"
    )
    __table_args__ = (
        CheckConstraint(
            "operator IN ('YAS', 'ORANGE', 'AIRTEL')",
            name="chk_sources_operator",
        ),
    )


# =====================================================
# 2. COLLECTION_RUNS
# =====================================================

class CollectionRun(Base):
    __tablename__ = "collection_runs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    source_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("sources.id"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="running", server_default=text("'running'"))
    offers_found: Mapped[int | None] = mapped_column(Integer, default=0, server_default=text("0"))
    error_message: Mapped[str | None] = mapped_column(Text)

    source = relationship("Source", back_populates="collection_runs")
    observations = relationship("Observation", back_populates="collection_run")

    __table_args__ = (
        CheckConstraint(
            "status IN ('running', 'success', 'failed', 'partial')",
            name="chk_collection_status",
        ),
    )


# =====================================================
# 3. OBSERVATIONS
# =====================================================

class Observation(Base):
    __tablename__ = "observations"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    source_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sources.id"), nullable=False
    )
    collection_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("collection_runs.id")
    )
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    raw_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    content_hash: Mapped[str | None] = mapped_column(String(128))
    processing_status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default=text("'pending'")
    )

    source = relationship("Source", back_populates="observations")
    collection_run = relationship(
        "CollectionRun", back_populates="observations"
    )
    offer_versions = relationship("OfferVersion", back_populates="observation")

    __table_args__ = (
        CheckConstraint(
            "processing_status IN ('pending', 'processed', 'error')",
            name="chk_observation_status",
        ),
    )


# =====================================================
# 4. OFFERS
# =====================================================

class Offer(Base):
    __tablename__ = "offers"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    operator: Mapped[str] = mapped_column(String(30), nullable=False)
    offer_key: Mapped[str] = mapped_column(String(150), nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(150))
    created_manually: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("FALSE")
    )
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    family: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="data",
        server_default=text("'data'")
    )
    subcategory: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("TRUE"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    versions = relationship("OfferVersion", back_populates="offer")
    source_tracking = relationship(
        "OfferSourceTracking",
        back_populates="offer"
    )
    manual_override = relationship(
        "OfferManualOverride", back_populates="offer", uselist=False
    )
    __table_args__ = (
        CheckConstraint(
            "operator IN ('YAS', 'ORANGE', 'AIRTEL')",
            name="chk_offers_operator",
        ),
        UniqueConstraint("operator", "offer_key", name="uq_offer_operator_key"),
        UniqueConstraint(
            "operator",
            "external_id",
            name="uq_offer_operator_external_id"
        ),
    )


# =====================================================
# 5. OFFER_SOURCE_TRACKING
# =====================================================

class OfferSourceTracking(Base):
    __tablename__ = "offer_source_tracking"

    id: Mapped[int] = mapped_column(
        BigInteger, Identity(), primary_key=True
    )

    offer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("offers.id", ondelete="CASCADE"),
        nullable=False
    )

    source_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("sources.id", ondelete="CASCADE"),
        nullable=False
    )

    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    consecutive_absences: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0")
    )

    withdrawal_candidate_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    withdrawal_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    last_checked_run_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("collection_runs.id")
    )

    offer = relationship(
        "Offer",
        back_populates="source_tracking"
    )

    source = relationship(
        "Source",
        back_populates="offer_tracking"
    )

    __table_args__ = (
        UniqueConstraint(
            "offer_id",
            "source_id",
            name="uq_offer_source_tracking"
        ),
        CheckConstraint(
            "consecutive_absences >= 0",
            name="chk_tracking_absences"
        ),
    )
 


# =====================================================
# 6. OFFER_VERSIONS
# =====================================================

class OfferVersion(Base):
    __tablename__ = "offer_versions"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    offer_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("offers.id"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    observation_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("observations.id")
    )
    offer_name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    price: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    currency: Mapped[str] = mapped_column(String(10), default="Ar", server_default=text("'Ar'"))
    validity_value: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    validity_unit: Mapped[str | None] = mapped_column(String(30))
    activation_code: Mapped[str | None] = mapped_column(String(100))
    channel: Mapped[str | None] = mapped_column(String(50))
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    offer = relationship("Offer", back_populates="versions")
    observation = relationship("Observation", back_populates="offer_versions")
    rights = relationship(
        "OfferRight", back_populates="offer_version",
        cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("price IS NULL OR price >= 0", name="chk_offer_price"),
        CheckConstraint("version_number > 0", name="chk_version_number"),
        UniqueConstraint("offer_id", "version_number", name="uq_offer_version"),
    )


# =====================================================
# 7. OFFER_RIGHTS
# =====================================================

class OfferRight(Base):
    __tablename__ = "offer_rights"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    offer_version_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("offer_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    right_type: Mapped[str] = mapped_column(String(30), nullable=False)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    unit: Mapped[str | None] = mapped_column(String(30))
    description: Mapped[str | None] = mapped_column(Text)
    conditions: Mapped[str | None] = mapped_column(Text)

    offer_version = relationship("OfferVersion", back_populates="rights")

    __table_args__ = (
        CheckConstraint(
            "right_type IN ('internet', 'calls', 'sms', 'social', 'other')",
            name="chk_right_type",
        ),
        CheckConstraint(
            "quantity IS NULL OR quantity >= 0",
            name="chk_right_quantity",
        ),
    )


# =====================================================
# INDEX
# =====================================================

Index("idx_sources_operator", Source.operator)
Index("idx_collection_runs_source", CollectionRun.source_id)
Index("idx_observations_collected_at", Observation.collected_at)
Index("idx_offers_operator", Offer.operator)
Index("idx_offer_versions_offer", OfferVersion.offer_id)
Index("idx_offer_rights_version", OfferRight.offer_version_id)

# =====================================================
# 8. CORRECTIONS MANUELLES DES OFFRES
# =====================================================

class OfferManualOverride(Base):
    """Valeurs administrateur prioritaires sur les données collectées."""

    __tablename__ = "offer_manual_overrides"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    offer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("offers.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    override_values: Mapped[dict] = mapped_column("values", JSONB, nullable=False, default=dict)
    updated_by: Mapped[str] = mapped_column(String(100), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    reason: Mapped[str | None] = mapped_column(Text)

    offer = relationship("Offer", back_populates="manual_override")


class OfferManualOverrideHistory(Base):
    """Journal immuable des corrections et restaurations administrateur."""

    __tablename__ = "offer_manual_override_history"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    offer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("offers.id", ondelete="CASCADE"),
        nullable=False,
    )
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    old_values: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    new_values: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    changed_by: Mapped[str] = mapped_column(String(100), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    reason: Mapped[str | None] = mapped_column(Text)

    offer = relationship("Offer")

    __table_args__ = (
        CheckConstraint(
            "action IN ('create', 'update', 'restore')",
            name="chk_manual_override_action",
        ),
        Index("idx_manual_override_history_offer", "offer_id", "changed_at"),
    )
