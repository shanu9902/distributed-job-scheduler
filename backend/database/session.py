from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from backend.config import settings

# Create engine with transaction-safe connection pool parameters
# pool_size and max_overflow are set to handle high concurrency under load
engine = create_engine(
    settings.DATABASE_URL,
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    """FastAPI Dependency that provides a database session context."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
