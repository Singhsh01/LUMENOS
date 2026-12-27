"""Command line. Talks to the same services as the web API, directly against the configured database."""

import json
import os
import shutil
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy import select

from .config import get_settings
from .db import get_engine, session_scope
from .errors import LumenosError
from .models import Project, User, new_id
from .services import accounts, assets, context, generation

app = typer.Typer(no_args_is_help=True, help="LUMENOS: a Creative Intelligence Operating System.", pretty_exceptions_enable=False)
groups = {n: typer.Typer(no_args_is_help=True, help=h) for n, h in {
    "providers": "AI providers and keys", "models": "Image models", "project": "Projects", "context": "Creative context",
    "generate": "Run a generation", "assets": "Asset library", "token": "API and MCP tokens", "benchmark": "Retrieval benchmark",
}.items()}
for _name, _group in groups.items():
    app.add_typer(_group, name=_name)

Json = Annotated[bool, typer.Option("--json", help="Machine-readable output")]
Email = Annotated[str, typer.Option("--user", envvar="LUMENOS_USER", help="Account email. Not needed when there is only one.")]
BACKEND = Path(__file__).resolve().parents[1]


@contextmanager
def acting(email: str = ""):
    try:
        with session_scope() as db:
            users = list(db.scalars(select(User).where(User.email == email.lower()) if email else select(User).limit(2)))
            if len(users) != 1:
                raise LumenosError("No such account." if email else "Run `lumenos init` first, or pass --user when there are several accounts.")
            yield db, accounts.Actor(users[0], "cli")
    except LumenosError as exc:
        typer.secho(exc.message, fg="red", err=True)
        raise typer.Exit(1) from exc


def _project(db, actor, ref: str) -> Project:
    matches = [p for p in accounts.list_projects(db, actor) if p.id.startswith(ref) or p.name.lower() == ref.lower()]
    if len(matches) != 1:
        raise LumenosError(f"{'Several projects match' if matches else 'No project matches'} {ref!r}.")
    return matches[0]


def show(rows, as_json: bool, line) -> None:
    if as_json:
        typer.echo(json.dumps(rows, indent=2, default=str, ensure_ascii=False))
    elif isinstance(rows, list) and not rows:
        typer.echo("Nothing here yet.")
    else:
        for row in rows if isinstance(rows, list) else [rows]:
            typer.echo(line(row))


def migrate() -> None:
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")


@app.command()
def init(email: str = typer.Option(..., prompt=True), name: str = typer.Option(..., prompt=True),
         password: str = typer.Option(..., prompt=True, hide_input=True, confirmation_prompt=True, envvar="LUMENOS_INIT_PASSWORD")):
    """Create the database and the first account."""
    if len(password) < 10:
        typer.secho("Use at least 10 characters for the password.", fg="red", err=True)
        raise typer.Exit(1)
    migrate()
    try:
        with session_scope() as db:
            accounts.register(db, email, name, password, force=True)
    except LumenosError as exc:
        typer.secho(exc.message, fg="red", err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Ready. Data lives in {get_settings().data_dir}. Start with `lumenos serve`.")


@app.command("migrate")
def migrate_command():
    """Bring the database schema up to date."""
    migrate()
    typer.echo("Database is up to date.")


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8400):
    """Run the API, with a worker inside it unless LUMENOS_EMBEDDED_WORKER=false."""
    import uvicorn

    uvicorn.run("lumenos.api.app:app", host=host, port=port)


@app.command()
def worker():
    """Run a separate background worker."""
    from .worker import Worker

    typer.echo("Worker started. Stop it with Ctrl+C.")
    w = Worker()
    try:
        w.loop()
    except KeyboardInterrupt:
        w.stop.set()


@app.command()
def doctor(as_json: Json = False):
    """Check the installation."""
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.script import ScriptDirectory

    checks = []

    def check(name, fn):
        try:
            checks.append({"check": name, "ok": True, "detail": fn()})
        except Exception as exc:
            checks.append({"check": name, "ok": False, "detail": str(exc).splitlines()[0][:200]})

    def schema():
        with get_engine().connect() as conn:
            current = MigrationContext.configure(conn).get_current_revision()
        head = ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini"))).get_current_head()
        if current != head:
            raise RuntimeError(f"Schema is at {current}, expected {head}. Run `lumenos migrate`.")
        return f"{get_engine().dialect.name}, revision {current}"

    def storage():
        path = get_settings().asset_dir
        if not os.access(path, os.W_OK):
            raise RuntimeError(f"{path} is not writable.")
        return f"{path}, {shutil.disk_usage(path).free // 2**30} GB free"

    def key_file():
        path = get_settings().data_dir / "secret.key"
        if get_settings().secret_key:
            return "from LUMENOS_SECRET_KEY"
        if path.exists() and path.stat().st_mode & 0o077:
            raise RuntimeError(f"{path} can be read by other users. Run chmod 600 on it.")
        return "local key file" if path.exists() else "created on first use"

    def providers():
        with acting() as (db, actor):
            names = [p["name"] for p in accounts.provider_status(db, actor) if p["configured"]]
        return ", ".join(names) or "none configured, so images cannot be generated yet"

    for name, fn in (("database", schema), ("storage", storage), ("encryption key", key_file), ("providers", providers)):
        check(name, fn)
    show(checks, as_json, lambda c: f"{'ok  ' if c['ok'] else 'FAIL'}  {c['check']}: {c['detail']}")
    if not all(c["ok"] for c in checks):
        raise typer.Exit(1)


@groups["providers"].command("list")
def providers_list(user: Email = "", as_json: Json = False):
    with acting(user) as (db, actor):
        show(accounts.provider_status(db, actor), as_json, lambda p: f"{p['id']:<10} {p['name']:<20} {p['status']}")


@groups["providers"].command("set-key")
def providers_set_key(provider: str, user: Email = "", key: str = typer.Option(..., prompt="API key", hide_input=True)):
    """Check a key with the provider and store it encrypted."""
    with acting(user) as (db, actor):
        typer.echo(accounts.save_credential(db, actor, provider, key)["message"])


@groups["models"].command("list")
def models_list(as_json: Json = False):
    from .providers.registry import all_models

    def line(m):
        price = "price unverified" if not m["prices"] else f"${min(m['prices'].values()):.3f} to ${max(m['prices'].values()):.3f}"
        return f"{m['provider']:<9} {m['id']:<24} {price:<20} up to {m['max_references']} references"

    show([m.dict() for m in all_models()], as_json, line)


@groups["models"].command("recommend")
def models_recommend(project: str, mode: str = "balanced", aspect_ratio: str = "", user: Email = "", as_json: Json = False):
    with acting(user) as (db, actor):
        rows = generation.route(db, actor, _project(db, actor, project).id, mode, aspect_ratio=aspect_ratio or None)
        show(rows, as_json, lambda r: f"{r['score']:.2f}  {r['name']:<24} {' '.join(r['blockers'] or r['reasons'])}")


@groups["project"].command("create")
def project_create(name: str, description: str = "", budget: float | None = None, user: Email = "", as_json: Json = False):
    with acting(user) as (db, actor):
        p = accounts.create_project(db, actor, name, description, budget)
        show({"id": p.id, "name": p.name}, as_json, lambda r: f"{r['id'][:8]}  {r['name']}")


@groups["project"].command("list")
def project_list(user: Email = "", as_json: Json = False):
    with acting(user) as (db, actor):
        show([{"id": p.id, "name": p.name} for p in accounts.list_projects(db, actor)], as_json, lambda r: f"{r['id'][:8]}  {r['name']}")


@groups["project"].command("export")
def project_export(project: str, out: Path = Path("."), user: Email = ""):
    """Write the project, its images and their manifests to a zip file."""
    from .services.export import export_zip

    with acting(user) as (db, actor):
        name, data = export_zip(db, actor, _project(db, actor, project).id)
        path = out / name if out.is_dir() else out
        path.write_bytes(data)
        typer.echo(f"Wrote {path}")


@groups["context"].command("add")
def context_add(project: str, kind: str, title: str, body: str, pin: bool = False, user: Email = ""):
    with acting(user) as (db, actor):
        context.add_item(db, actor, _project(db, actor, project).id, kind, title, body, pinned=pin)
        typer.echo(f"Added {title}.")


@groups["context"].command("inspect")
def context_inspect(project: str, prompt: str, strategy: str = "task", budget: int = 600, user: Email = "", as_json: Json = False):
    """Show what a model would receive for this prompt, and what was left out."""
    with acting(user) as (db, actor):
        p = context.build(db, actor, _project(db, actor, project).id, prompt, strategy, budget)
    if as_json:
        typer.echo(json.dumps(p.dict(), indent=2, ensure_ascii=False))
        return
    typer.echo(p.final_prompt + "\n")
    for e in p.included:
        typer.echo(f"in   {e['score']:.2f}  {e['title']}: {'; '.join(e['why'])}")
    for e in p.excluded:
        typer.echo(f"out  {e['score'] or 0:.2f}  {e['title']}: {e['detail']}")
    for c in p.conflicts:
        typer.echo(f"conflict ({c['about']}): {c['left_title']} / {c['right_title']}, {c['resolution'].replace('_', ' ')}")
    typer.echo(f"About {p.tokens['context']} of {budget} context tokens used.")


@groups["generate"].command("image")
def generate_image(project: str, prompt: str, provider: str = typer.Option(...), model: str = typer.Option(...),
                   aspect_ratio: str = "1:1", bare: bool = typer.Option(False, help="Send the prompt without project context"),
                   yes: bool = typer.Option(False, "--yes", help="Approve the estimated cost"), out: Path = Path("."),
                   user: Email = "", as_json: Json = False):
    """Generate one image and save it here."""
    from .worker import drain

    request = dict(prompt=prompt, provider=provider, model=model, params={"aspect_ratio": aspect_ratio}, reference_ids=[],
                   context_mode="none" if bare else "assembled")
    with acting(user) as (db, actor):
        pid = _project(db, actor, project).id
        cost = generation.plan(db, actor, pid, **request)["estimated_cost_usd"]
        if not yes:
            typer.confirm(f"Estimated cost: {'unknown' if cost is None else f'${cost:.3f}'}. Continue?", abort=True)
        gid = generation.submit(db, actor, pid, idempotency_key=new_id(), approved=True, **request)[0].id
    drain()
    with acting(user) as (db, actor):
        g = generation.get(db, actor, gid)
        if g.status != "succeeded":
            raise LumenosError(g.error_message or f"The generation {g.status}.")
        files = []
        for a in generation.outputs(db, gid):
            src = assets.file_path(a)
            files.append(str(shutil.copy(src, out / f"lumenos-{a.id[:8]}{src.suffix}")))
        show({"generation": gid, "files": files}, as_json, lambda r: "Saved " + ", ".join(r["files"]))


@groups["assets"].command("search")
def assets_search(project: str, query: Annotated[str, typer.Argument()] = "", user: Email = "", as_json: Json = False):
    with acting(user) as (db, actor):
        rows = [{"id": a.id, "origin": a.origin, "title": a.title} for a in assets.search(db, actor, _project(db, actor, project).id, query)]
        show(rows, as_json, lambda r: f"{r['id'][:8]}  {r['origin']:<9}  {r['title'][:80]}")


@groups["token"].command("create")
def token_create(name: str, scope: Annotated[list[str], typer.Option(help="read, write or generate; repeatable")] = ["read"],  # noqa: B006
                 project: Annotated[list[str], typer.Option(help="Limit to these projects; repeatable")] = [], user: Email = ""):  # noqa: B006
    """Create a token for the API or the MCP server. It is shown once."""
    with acting(user) as (db, actor):
        token, _ = accounts.create_api_token(db, actor, name, scope, [_project(db, actor, p).id for p in project])
        typer.echo(token)


@groups["benchmark"].command("run")
def benchmark_run(out: Path | None = None, as_json: Json = False):
    """Measure the context retrieval strategies on the bundled dataset. Needs no key and no database."""
    from .evaluation.benchmark import run

    result = run()
    if out:
        out.write_text(json.dumps(result, indent=2) + "\n")
    if as_json:
        typer.echo(json.dumps(result, indent=2))
        return
    for split in ("tuning", "held_out"):
        typer.echo(f"\n{split} ({result['cases'][split]} prompts)\n{'':<12}{'situational items':^27}{'all items':^21}")
        typer.echo(f"{'strategy':<12}{'recall':>8}{'precision':>11}{'F1':>7}{'recall':>10}{'precision':>11}{'tokens':>8}")
        for name, row in result["results"].items():
            m, x = row[split], row[split]["situational"]
            typer.echo(f"{name:<12}{x['recall']:>8.2f}{x['precision']:>11.2f}{x['f1']:>7.2f}{m['recall']:>10.2f}{m['precision']:>11.2f}{m['tokens']:>8.0f}")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
