from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import settings


# ==========================================
# DATABASE CONFIGURATION
# ==========================================

database_url = settings.database_url.strip()

if database_url.startswith("postgres://"):

    database_url = database_url.replace(
        "postgres://",
        "postgresql+psycopg://",
        1
    )

elif database_url.startswith("postgresql://"):

    database_url = database_url.replace(
        "postgresql://",
        "postgresql+psycopg://",
        1
    )


url = make_url(database_url)


# ==========================================
# SQLITE CONNECTION
# ==========================================

if url.get_backend_name() == "sqlite":

    engine = create_engine(
        url,
        connect_args={
            "check_same_thread": False
        },
        future=True
    )


# ==========================================
# POSTGRESQL CONNECTION
# ==========================================

elif url.get_backend_name() == "postgresql":

    engine = create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=5,
        max_overflow=5,
        pool_timeout=30,
        connect_args={
            "connect_timeout": 20
        },
        future=True
    )

else:

    raise RuntimeError(
        "Unsupported database. Use SQLite or PostgreSQL."
    )


# ==========================================
# DATABASE SESSION
# ==========================================

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    future=True
)


Base = declarative_base()


# ==========================================
# DATABASE DEPENDENCY
# ==========================================

def get_db():

    db = SessionLocal()

    try:

        yield db

    except Exception:

        db.rollback()
        raise

    finally:

        db.close()