from alembic import context

from app.database import engine
from app.models import Base


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


# Tests supply a connection scoped to a disposable PostgreSQL schema.
connection = context.config.attributes.get("connection")
if connection is None:
    with engine.connect() as connection:
        migrate(connection)
else:
    migrate(connection)
