"""
Database setup and session management.
"""
import logging
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base, User
from app.security import hash_password

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/properties.db")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

logger = logging.getLogger(__name__)


def init_db():
    """Crea tablas y sincroniza usuario admin con .env"""

    Base.metadata.create_all(bind=engine)

    username = os.getenv("APP_USERNAME", "admin")
    password = os.getenv("APP_PASSWORD", "")

    # Si no hay password en .env, no hacemos nada
    if not password:
        return

    db = SessionLocal()

    try:
        # Buscar si el usuario ya existe
        user = db.query(User).filter(User.username == username).first()

        if user:
            # 🔄 Si existe, sincronizamos password con .env
            user.password_hash = hash_password(password)
        else:
            # 🆕 Si no existe, lo creamos
            db.add(User(
                username=username,
                password_hash=hash_password(password),
            ))

        db.commit()

    except Exception as e:
        db.rollback()
        raise e

    finally:
        db.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()