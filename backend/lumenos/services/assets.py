import hashlib
import io
import os
from pathlib import Path

from PIL import Image, ImageOps
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..context.text import bm25
from ..errors import LumenosError, NotFound
from ..models import Asset, ContextPackage, Feedback, Generation, Relation
from .accounts import Actor, audit, get_project

FORMATS = {"PNG": ("image/png", "png"), "JPEG": ("image/jpeg", "jpg"), "WEBP": ("image/webp", "webp")}
THUMB = 640


def inspect(data: bytes) -> tuple[Image.Image, str, str]:
    """Trust the bytes, not the file name or the declared type."""
    settings = get_settings()
    try:
        image = Image.open(io.BytesIO(data), formats=list(FORMATS))
        if image.width * image.height > settings.max_image_megapixels * 1_000_000:
            raise LumenosError(f"Images can have at most {settings.max_image_megapixels} megapixels.")
        mime, ext = FORMATS[image.format]
        image.load()
    except LumenosError:
        raise
    except Exception as exc:
        raise LumenosError("This file is not a readable PNG, JPEG or WebP image.") from exc
    return image, mime, ext


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{os.getpid()}.{os.urandom(4).hex()}.tmp")
    temp.write_bytes(data)
    temp.replace(path)


def palette_of(image: Image.Image, count: int = 5) -> list[str]:
    small = image.convert("RGB").resize((64, 64)).quantize(colors=count, method=Image.Quantize.MEDIANCUT)
    raw, used = small.getpalette(), sorted(small.getcolors(), reverse=True)
    return ["#" + bytes(raw[i * 3 : i * 3 + 3]).hex() for _, i in used]


def store(db: Session, project_id: str, data: bytes, title: str, origin: str, generation_id: str | None = None) -> Asset:
    image, mime, ext = inspect(data)
    digest = hashlib.sha256(data).hexdigest()
    # Content-addressed inside the project: the key never contains user input.
    key = f"{project_id}/{digest[:2]}/{digest}.{ext}"
    path = get_settings().asset_dir / key
    if not path.exists():
        _write(path, data)
    thumb = path.with_suffix(".thumb.webp")
    if not thumb.exists():
        small = ImageOps.exif_transpose(image)
        small.thumbnail((THUMB, THUMB))
        out = io.BytesIO()
        small.convert("RGBA" if "A" in small.getbands() else "RGB").save(out, "WEBP", quality=82)
        _write(thumb, out.getvalue())
    asset = Asset(project_id=project_id, generation_id=generation_id, origin=origin, title=title[:200] or "Untitled",
                  sha256=digest, mime=mime, width=image.width, height=image.height, bytes=len(data), storage_key=key,
                  palette=palette_of(image))
    db.add(asset)
    db.flush()
    return asset


def upload(db: Session, actor: Actor, project_id: str, data: bytes, title: str) -> Asset:
    get_project(db, actor, project_id, "write")
    if len(data) > get_settings().max_upload_mb * 1024 * 1024:
        raise LumenosError(f"Files can be at most {get_settings().max_upload_mb} MB.")
    asset = store(db, project_id, data, title, "imported")
    audit(db, actor, "asset.import", project_id, asset=asset.id)
    return asset


def get_asset(db: Session, actor: Actor, asset_id: str, scope: str = "read") -> Asset:
    asset = db.get(Asset, asset_id)
    if not asset:
        raise NotFound("Asset not found.")
    get_project(db, actor, asset.project_id, scope)
    return asset


def file_path(asset: Asset, thumb: bool = False) -> Path:
    path = get_settings().asset_dir / asset.storage_key
    path = path.with_suffix(".thumb.webp") if thumb else path
    if not path.exists():
        raise NotFound("The file for this asset is missing from storage.")
    return path


def search(db: Session, actor: Actor, project_id: str, query: str = "", origin: str = "", model: str = "",
           favourite: bool = False, limit: int = 60) -> list[Asset]:
    get_project(db, actor, project_id)
    q = select(Asset, Generation).outerjoin(Generation, Asset.generation_id == Generation.id)
    q = q.where(Asset.project_id == project_id).order_by(Asset.created_at.desc())
    if origin:
        q = q.where(Asset.origin == origin)
    if model:
        q = q.where(Generation.model == model)
    if favourite:
        q = q.where(Asset.favourite)
    rows = db.execute(q).all()
    if query.strip():
        docs = [f"{a.title} {' '.join(a.tags)} {g.prompt if g else ''}" for a, g in rows]
        scored = sorted(zip(bm25(query, docs), range(len(rows)), strict=True), key=lambda p: (-p[0], p[1]))
        rows = [rows[n] for score, n in scored if score > 0]
    return [a for a, _ in rows[:limit]]


def delete(db: Session, actor: Actor, asset_id: str) -> None:
    asset = get_asset(db, actor, asset_id, "write")
    for edge in db.scalars(select(Relation).where((Relation.src_id == asset.id) | (Relation.dst_id == asset.id))):
        db.delete(edge)
    key, project_id = asset.storage_key, asset.project_id
    db.delete(asset)
    db.flush()
    if not db.scalar(select(func.count()).select_from(Asset).where(Asset.storage_key == key)):
        path = get_settings().asset_dir / key
        path.unlink(missing_ok=True)
        path.with_suffix(".thumb.webp").unlink(missing_ok=True)
    audit(db, actor, "asset.delete", project_id, asset=asset_id)


def lineage(db: Session, actor: Actor, asset_id: str) -> dict:
    """Walk the graph outwards from an asset, through generations, context, references and revisions."""
    asset = get_asset(db, actor, asset_id)
    edges = list(db.scalars(select(Relation).where(Relation.project_id == asset.project_id)))
    adjacent: dict[str, list[Relation]] = {}
    for e in edges:
        adjacent.setdefault(e.src_id, []).append(e)
        adjacent.setdefault(e.dst_id, []).append(e)
    seen, queue, kept = {asset.id}, [(asset.id, 0)], {}
    while queue:
        node, depth = queue.pop(0)
        for e in adjacent.get(node, []) if depth < 6 else []:
            # A context item is a leaf: following it would drag in every other generation that used it.
            if (e.dst_id == node and e.dst_type == "context") or len(seen) > 80:
                continue
            kept[e.id] = e
            other = e.dst_id if e.src_id == node else e.src_id
            if other not in seen:
                seen.add(other)
                queue.append((other, depth + 1))
    nodes = {}
    for e in kept.values():
        nodes[e.src_id], nodes[e.dst_id] = e.src_type, e.dst_type
    nodes.setdefault(asset.id, "asset")
    return {
        "root": asset.id,
        "nodes": [_describe(db, kind, nid) for nid, kind in nodes.items()],
        "edges": [{"id": e.id, "from": e.src_id, "to": e.dst_id, "rel": e.rel, "verified": e.verified} for e in kept.values()],
    }


def _describe(db, kind, node_id) -> dict:
    from ..models import ContextItem

    if kind == "asset" and (a := db.get(Asset, node_id)):
        return {"id": node_id, "type": kind, "label": a.title, "origin": a.origin}
    if kind == "generation" and (g := db.get(Generation, node_id)):
        return {"id": node_id, "type": kind, "label": g.prompt[:90], "model": g.model, "status": g.status}
    if kind == "context" and (c := db.get(ContextItem, node_id)):
        return {"id": node_id, "type": kind, "label": c.title, "kind": c.kind, "authority": c.authority}
    return {"id": node_id, "type": kind, "label": "Deleted"}


def manifest(db: Session, actor: Actor, asset_id: str) -> dict:
    asset = get_asset(db, actor, asset_id)
    out = {
        "schema": "lumenos.manifest/1",
        "asset": {"id": asset.id, "origin": asset.origin, "sha256": asset.sha256, "mime": asset.mime,
                  "width": asset.width, "height": asset.height, "created_at": asset.created_at.isoformat()},
        "generation": None, "context_package": None,
        "feedback": [
            {"verdict": f.verdict, "aspect": f.aspect, "note": f.note}
            for f in db.scalars(select(Feedback).where(Feedback.asset_id == asset.id))
        ],
        "reproducibility": "Not applicable: this asset was imported.",
    }
    if asset.generation_id and (g := db.get(Generation, asset.generation_id)):
        seed = g.params.get("seed")
        out["generation"] = {
            "id": g.id, "parent_id": g.parent_id, "group_id": g.group_id, "original_prompt": g.prompt,
            "final_prompt": g.final_prompt, "context_mode": g.context_mode, "provider": g.provider, "model": g.model,
            "params": g.params, "reference_ids": g.reference_ids, "provider_metadata": g.response_meta,
            "estimated_cost_usd": g.estimated_cost_usd, "actual_cost_usd": g.actual_cost_usd,
            "started_at": g.started_at and g.started_at.isoformat(), "finished_at": g.finished_at and g.finished_at.isoformat(),
        }
        if g.package_id and (p := db.get(ContextPackage, g.package_id)):
            out["context_package"] = {"digest": p.digest, **p.data}
        if asset.origin == "fixture":
            out["reproducibility"] = "Test fixture. Drawn by code, not by an AI model."
        elif seed is not None:
            out["reproducibility"] = f"Seed {seed} is recorded. The provider can still change the model behind this id."
        else:
            out["reproducibility"] = "No seed was recorded, so running it again will give a different image."
    return out
