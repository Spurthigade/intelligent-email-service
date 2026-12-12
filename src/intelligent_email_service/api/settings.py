from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from intelligent_email_service.api.deps import AppDeps, Deps
from intelligent_email_service.models.settings import (
    KEYED_PROVIDERS,
    KeyedProvider,
    ModelSettings,
    Provider,
)
from intelligent_email_service.store.settings import (
    get_model_settings,
    save_model_settings,
)

router = APIRouter(prefix="/settings")


class ModelSettingsOut(BaseModel):
    provider: Provider
    model: str
    api_keys: dict[KeyedProvider, bool]


@router.get("/model")
async def get_model(deps: Deps) -> ModelSettingsOut:
    return _model_settings_out(deps)


@router.put("/model")
async def put_model(body: ModelSettings, deps: Deps) -> ModelSettingsOut:
    if body.provider != "ollama" and deps.keys.get_api_key(body.provider) is None:
        raise HTTPException(409, f"Save an API key for {body.provider} first")
    save_model_settings(deps.db, body)
    return _model_settings_out(deps)


class ApiKeyIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    api_key: str = Field(min_length=1, max_length=500, repr=False)


@router.put("/api-keys/{provider}", status_code=204)
async def put_api_key(provider: str, body: ApiKeyIn, deps: Deps) -> None:
    if provider not in KEYED_PROVIDERS:
        raise HTTPException(404, f"No API key is used for provider {provider!r}")
    deps.keys.set_api_key(provider, body.api_key)


def _model_settings_out(deps: AppDeps) -> ModelSettingsOut:
    active = get_model_settings(deps.db) or deps.default_model
    return ModelSettingsOut(
        provider=active.provider,
        model=active.model,
        api_keys={p: deps.keys.get_api_key(p) is not None for p in KEYED_PROVIDERS},
    )
