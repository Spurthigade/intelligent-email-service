import sqlite3

from intelligent_email_service.models.settings import ModelSettings


def get_model_settings(db: sqlite3.Connection) -> ModelSettings | None:
    row = db.execute("SELECT provider, model FROM settings WHERE id = 1").fetchone()
    return ModelSettings.model_validate(dict(row)) if row else None


def save_model_settings(db: sqlite3.Connection, settings: ModelSettings) -> None:
    with db:
        db.execute(
            "INSERT INTO settings (id, provider, model) VALUES (1, ?, ?)"
            " ON CONFLICT (id) DO UPDATE"
            " SET provider = excluded.provider, model = excluded.model",
            (settings.provider, settings.model),
        )
