import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.config import settings
from app.db import Base, get_db
from app.main import app

# drop_all wipes everything and this makes sure it can never touch the dev database
assert settings.test_database_url and settings.test_database_url != settings.database_url

test_engine = create_engine(settings.test_database_url)
TestSession = sessionmaker(bind=test_engine, autoflush=False)

@pytest.fixture(autouse=True)
def fresh_tables():
    Base.metadata.drop_all(test_engine)
    Base.metadata.create_all(test_engine)

@pytest.fixture
def client():
    def use_test_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = use_test_db
    yield TestClient(app)
    app.dependency_overrides.clear()

@pytest.fixture
def make_user(client):
    # registers and logs in a user and hands back the auth header
    def make(email="a@example.com"):
        creds = {"email": email, "password": "password123"}
        client.post("/auth/register", json=creds)
        token = client.post("/auth/login", json=creds).json()["access_token"]
        return {"Authorization": "Bearer " + token}
    return make

@pytest.fixture
def session_factory():
    return TestSession
