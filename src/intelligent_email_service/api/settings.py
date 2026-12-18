from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from intelligent_email_service.api.deps import AppDeps, Deps
from intelligent_email_service.keychain import api_key_entry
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
    return await _model_settings_out(deps)


@router.put("/model")
async def put_model(body: ModelSettings, deps: Deps) -> ModelSettingsOut:
    if body.provider != "ollama" and not await _has_api_key(deps, body.provider):
        raise HTTPException(409, f"Save an API key for {body.provider} first")
    save_model_settings(deps.db, body)
    return await _model_settings_out(deps)


class ModelStatus(BaseModel):
    problem: str | None


@router.get("/model/status")
async def get_model_status(deps: Deps) -> ModelStatus:
    return ModelStatus(problem=await deps.model_problem())


class ApiKeyIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    api_key: str = Field(min_length=1, max_length=500, repr=False)


@router.put("/api-keys/{provider}", status_code=204)
async def put_api_key(provider: str, body: ApiKeyIn, deps: Deps) -> None:
    if provider not in KEYED_PROVIDERS:
        raise HTTPException(404, f"No API key is used for provider {provider!r}")
    await deps.keychain.set(api_key_entry(provider), body.api_key)


async def _has_api_key(deps: AppDeps, provider: KeyedProvider) -> bool:
    return await deps.keychain.get(api_key_entry(provider)) is not None


async def _model_settings_out(deps: AppDeps) -> ModelSettingsOut:
    active = get_model_settings(deps.db) or deps.default_model
    return ModelSettingsOut(
        provider=active.provider,
        model=active.model,
        api_keys={p: await _has_api_key(deps, p) for p in KEYED_PROVIDERS},
    )
