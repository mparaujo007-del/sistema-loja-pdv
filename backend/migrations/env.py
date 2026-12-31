"""Use the application metadata and an optional isolated test connection."""

import logging

from alembic import context

from app import models  # noqa: F401
from app.database import Base, engine

logging.basicConfig(level=logging.INFO)
logging.getLogger("alembic").setLevel(logging.INFO)


def run_migrations(**kwargs) -> None:
    context.configure(
        target_metadata=Base.metadata,
        render_as_batch=True,
        transactional_ddl=True,
        **kwargs,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations(url=engine.url, literal_binds=True)
elif "connection" in context.config.attributes:
    run_migrations(connection=context.config.attributes["connection"])
else:
    with engine.connect() as connection:
        run_migrations(connection=connection)
