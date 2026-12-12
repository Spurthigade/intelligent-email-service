from fastapi import APIRouter, HTTPException, Response

from intelligent_email_service.api.deps import Deps
from intelligent_email_service.store import digests as store
from intelligent_email_service.store.digests import Digest, DigestSummary

router = APIRouter()


@router.get("/digests")
async def list_digests(deps: Deps) -> list[DigestSummary]:
    return store.list_digests(deps.db)


@router.get("/digests/{digest_id}")
async def get_digest(digest_id: int, deps: Deps) -> Digest:
    digest = store.get_digest(deps.db, digest_id)
    if digest is None:
        raise HTTPException(404, f"Trash Digest {digest_id} not found.")
    return digest


@router.delete("/digests/{digest_id}", status_code=204)
async def delete_digest(digest_id: int, deps: Deps) -> Response:
    if not store.delete_digest(deps.db, digest_id):
        raise HTTPException(404, f"Trash Digest {digest_id} not found.")
    return Response(status_code=204)
