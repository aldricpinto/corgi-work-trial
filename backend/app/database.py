import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, make_url
from sqlalchemy.orm import Session

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def local_url() -> URL:
    return URL.create("postgresql+psycopg", username="corgi", password=os.environ["POSTGRES_PASSWORD"],
                      host="127.0.0.1", port=55432, database="corgi")


url = os.getenv("DATABASE_URL")
engine = create_engine(make_url(url).set(drivername="postgresql+psycopg") if url else local_url(),
                       pool_pre_ping=True, hide_parameters=True)


def get_session():
    with Session(engine) as session:
        yield session
