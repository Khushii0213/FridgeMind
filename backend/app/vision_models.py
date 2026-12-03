from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class FridgeScan(Base):
    __tablename__ = 'fridge_scans'
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey('households.id', ondelete='CASCADE'), index=True)
    refrigerator_id: Mapped[int] = mapped_column(ForeignKey('refrigerators.id', ondelete='CASCADE'), index=True)
    filename: Mapped[str] = mapped_column(String(160))
    storage_key: Mapped[str] = mapped_column(String(80), unique=True)
    width: Mapped[int]
    height: Mapped[int]
    status: Mapped[str] = mapped_column(String(30), default='uploaded')
    demo: Mapped[bool] = mapped_column(Boolean, default=False)
    analysis_status: Mapped[dict] = mapped_column(JSON, default=dict)
    spatial: Mapped[dict] = mapped_column(JSON, default=dict)
    snapshot: Mapped[list] = mapped_column(JSON, default=list)
    inventory_snapshot: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DetectionResult(Base):
    __tablename__ = 'detection_results'
    __table_args__ = (CheckConstraint('confidence IS NULL OR (confidence >= 0 AND confidence <= 1)'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey('fridge_scans.id', ondelete='CASCADE'), index=True)
    inventory_id: Mapped[int | None] = mapped_column(ForeignKey('inventory_products.id', ondelete='SET NULL'), index=True)
    label: Mapped[str] = mapped_column(String(120))
    name: Mapped[str] = mapped_column(String(120))
    confidence: Mapped[float | None]
    category: Mapped[str] = mapped_column(String(40), default='Other')
    location: Mapped[str] = mapped_column(String(80), default='Middle shelf')
    bbox: Mapped[list] = mapped_column(JSON, default=list)
    source: Mapped[str] = mapped_column(String(50), default='yolo')
    dismissed: Mapped[bool] = mapped_column(Boolean, default=False)


class SegmentationResult(Base):
    __tablename__ = 'segmentation_results'
    id: Mapped[int] = mapped_column(primary_key=True)
    detection_id: Mapped[int] = mapped_column(ForeignKey('detection_results.id', ondelete='CASCADE'), unique=True)
    model: Mapped[str] = mapped_column(String(80))
    path: Mapped[str] = mapped_column(String(80))
    bbox: Mapped[list] = mapped_column(JSON)
    area_pixels: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GeneratedImage(Base):
    __tablename__ = 'generated_images'
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey('households.id', ondelete='CASCADE'), index=True)
    scan_id: Mapped[int | None] = mapped_column(ForeignKey('fridge_scans.id', ondelete='SET NULL'), index=True)
    recipe_id: Mapped[int | None] = mapped_column(ForeignKey('recipes.id', ondelete='SET NULL'))
    kind: Mapped[str] = mapped_column(String(30))
    prompt: Mapped[str] = mapped_column(Text)
    path: Mapped[str] = mapped_column(String(80), unique=True)
    provider: Mapped[str] = mapped_column(String(70))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
