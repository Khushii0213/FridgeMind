from logging.config import fileConfig

from alembic import context

from app import commerce_models, models, vision_models  # noqa: F401
from app.database import Base, engine


config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)


def run_offline():
    context.configure(
        url=engine.url,
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_online():
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
