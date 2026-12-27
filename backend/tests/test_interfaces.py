import asyncio
import json
import os
import sys

from conftest import generate
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from typer.testing import CliRunner

from lumenos.cli import app
from lumenos.evaluation.benchmark import run
from lumenos.worker import drain


def test_mcp_over_real_stdio(client, project):
    make = lambda *s: client.post("/api/v1/tokens", json={"name": "t", "scopes": list(s), "project_ids": [project]}).json()["token"]  # noqa: E731
    gid = generate(client, project).json()[0]["id"]
    drain()

    async def talk(token, calls):
        params = StdioServerParameters(command=sys.executable, args=["-m", "lumenos.mcp_server"], env={**os.environ, "LUMENOS_API_TOKEN": token})
        async with stdio_client(params) as streams, ClientSession(*streams) as session:
            await session.initialize()
            names = {t.name for t in (await session.list_tools()).tools}
            return names, [await session.call_tool(n, a) for n, a in calls]

    fixture = {"project_id": project, "prompt": "The car", "provider": "fixture", "model": "fixture-card"}
    names, out = asyncio.run(talk(make("read"), [
        ("list_projects", {}), ("build_context_package", {"project_id": project, "prompt": "Mira at work"}),
        ("get_generation_status", {"generation_id": gid}), ("plan_generation", fixture), ("submit_generation", fixture),
        ("get_creative_context", {"project_id": "0" * 32}),
    ]))
    assert len(names) == 13 and "submit_generation" in names
    assert [r.isError for r in out] == [False, False, False, False, True, True]
    assert "Mira" in {e["title"] for e in json.loads(out[1].content[0].text)["included"]}
    assert "generate permission" in out[4].content[0].text
    _, out = asyncio.run(talk(make("read", "generate"), [("submit_generation", fixture)]))
    assert not out[0].isError and json.loads(out[0].content[0].text)["status"] == "queued"


def test_cli(client, project, tmp_path):
    cli = CliRunner()

    def call(*args, ok=True):
        r = cli.invoke(app, list(args))
        assert (r.exit_code == 0) is ok, r.output
        return r.output

    assert "Aria One launch" in call("project", "list")
    assert json.loads(call("context", "inspect", "Aria One launch", "Mira", "--json"))["included"]
    saved = json.loads(call("generate", "image", "Aria One launch", "The car", "--provider", "fixture", "--model", "fixture-card", "--yes", "--out", str(tmp_path), "--json"))
    assert os.path.getsize(saved["files"][0]) > 1000
    assert "fixture" in call("assets", "search", "Aria One launch", "car")
    assert "Wrote" in call("project", "export", "Aria One launch", "--out", str(tmp_path))
    assert "No project matches" in call("project", "export", "Nope", ok=False)
    assert "database" in call("doctor")
    assert "price unverified" in call("models", "list")


def test_benchmark_is_repeatable_and_labels_exist():
    a, b = run(), run()
    strip = lambda r: {k: {s: v[s]["situational"] for s in ("tuning", "held_out")} for k, v in r["results"].items()}  # noqa: E731
    assert strip(a) == strip(b) and a["cases"]["held_out"] > a["cases"]["tuning"]
    assert strip(a)["everything"]["held_out"]["recall"] == 1.0
