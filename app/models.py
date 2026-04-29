"""
SQLAlchemy ORM models.
"""
from datetime import datetime

from sqlalchemy import (
    Column, Integer, Float, String, Text, DateTime, ForeignKey, Boolean
)
from sqlalchemy.orm import relationship, declarative_base

Base = declarative_base()


class Property(Base):
    __tablename__ = "properties"

    id = Column(Integer, primary_key=True)
    external_id = Column(String, nullable=False)       # hash(source+url)
    source = Column(String, nullable=False)            # "bienesyraices.es"
    url = Column(String, nullable=False, unique=True)
    title = Column(String)
    address = Column(String)
    price = Column(Float)
    area_m2 = Column(Float)
    rooms = Column(Integer)
    bathrooms = Column(Integer)
    property_type = Column(String)
    operation_type = Column(String)
    description = Column(Text)
    image_url = Column(String)
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    price_history = relationship(
        "PriceHistory", back_populates="property", cascade="all, delete-orphan"
    )


class PriceHistory(Base):
    __tablename__ = "price_history"

    id = Column(Integer, primary_key=True)
    property_id = Column(Integer, ForeignKey("properties.id"), nullable=False)
    price = Column(Float)
    recorded_at = Column(DateTime, default=datetime.utcnow)

    property = relationship("Property", back_populates="price_history")


class ScrapeLog(Base):
    __tablename__ = "scrape_logs"

    id = Column(Integer, primary_key=True)
    source = Column(String, nullable=False)
    started_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime)
    new_count = Column(Integer, default=0)
    changed_count = Column(Integer, default=0)
    total_count = Column(Integer, default=0)
    error_count = Column(Integer, default=0)
    error_message = Column(Text)


class Settings(Base):
    __tablename__ = "settings"

    key = Column(String, primary_key=True)
    value = Column(String, nullable=True)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
