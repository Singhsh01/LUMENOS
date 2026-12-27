import io
import json
import re
import zipfile

from sqlalchemy.orm import Session

from . import assets, context
from .accounts import Actor, get_project


def export_zip(db: Session, actor: Actor, project_id: str) -> tuple[str, bytes]:
    """The whole project in open formats: context as JSON, every image, and one manifest per image."""
    project = get_project(db, actor, project_id)
    memory = context.list_memory(db, actor, project_id)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        z.writestr("project.json", json.dumps({
            "schema": "lumenos.project/1", "name": project.name, "description": project.description,
            "context": [{"kind": i.kind, "title": i.title, "body": i.body, "authority": i.authority, "pinned": i.pinned,
                         "version": i.version, "history": i.history} for i in context.list_items(db, actor, project_id)],
            "memory": [{"text": p.text, "status": p.status, "kind": p.kind} for p in memory["proposals"]],
        }, indent=2, ensure_ascii=False))
        for asset in assets.search(db, actor, project_id, limit=100_000):
            path = assets.file_path(asset)
            z.write(path, f"assets/{asset.id}{path.suffix}")
            z.writestr(f"manifests/{asset.id}.json", json.dumps(assets.manifest(db, actor, asset.id), indent=2, ensure_ascii=False))
    slug = re.sub(r"[^a-z0-9]+", "-", project.name.lower()).strip("-") or "project"
    return f"lumenos-{slug}.zip", out.getvalue()
