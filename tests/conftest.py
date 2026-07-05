import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import sys
import os

# Append project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 1. Mock Redis BEFORE importing any backend components
class MockRedis:
    def __init__(self, *args, **kwargs):
        self.published_messages = []

    def ping(self):
        return True

    def publish(self, channel, message):
        self.published_messages.append((channel, message))
        return 1

    def set(self, key, value, ex=None, nx=False):
        return True

    def get(self, key):
        return None

    def delete(self, key):
        return True
        
    def eval(self, *args, **kwargs):
        return 1
        
    def pubsub(self):
        return self

    def subscribe(self, *args, **kwargs):
        pass

    def get_message(self, *args, **kwargs):
        return None

# Override redis module classes
import redis
redis.Redis = lambda *args, **kwargs: MockRedis()
# Connection pool overrides
class MockConnectionPool:
    @classmethod
    def from_url(cls, *args, **kwargs):
        return cls()
redis.ConnectionPool = MockConnectionPool

# 2. Now import backend main application
from backend.config import settings
settings.ENV = "testing"
from backend.database.session import Base, get_db
from backend.main import app

# 3. Setup in-memory SQLite database
DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

@pytest.fixture(scope="function")
def db_session():
    # Create tables
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        # Drop tables
        Base.metadata.drop_all(bind=engine)

@pytest.fixture(scope="function")
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
