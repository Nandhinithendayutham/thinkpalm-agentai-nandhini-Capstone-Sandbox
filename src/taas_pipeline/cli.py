"""Command line interface:  taas --help"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from taas_pipeline.config import get_settings
from taas_pipeline.memory import LongTermMemory
from taas_pipeline.models import AnalysisResult
from taas_pipeline.pipeline import Orchestrator
from taas_pipeline.tools import exporter
from taas_pipeline.tools.document_reader import DocumentError

app = typer.Typer(help="PRD -> Agent 1 test cases -> Agent 2 coverage gaps -> Agent 1 fixes -> final test cases.",
                  no_args_is_help=True, add_completion=False)
memory_app = typer.Typer(help="Inspect or reset long-term memory.", no_args_is_help=True)
app.add_typer(memory_app, name="memory")
console = Console()
STYLE = {"TestGenerationAgent": "cyan", "CoverageGapAgent": "magenta", "Orchestrator": "white"}


def _event(e: dict[str, Any]) -> None:
    agent = e.get("agent") or e.get("from", "")
    color = STYLE.get(agent, "white")
    if e["type"] == "tool_call":
        console.print(f"  [{color}]{agent}[/] -> tool [bold]{e['tool']}[/] {'[green]ok[/]' if e['ok'] else '[red]error[/]'}")
    elif e["type"] == "handoff":
        console.print(f"  [bold yellow]handoff[/] {e['from']} -> {e['to']}")
    elif e["type"] == "log":
        console.print(f"[{color}]{agent}[/]: {e['message']}")
        for key in ("plan", "decisions"):
            for item in e.get(key, [])[:12]:
                console.print(f"      [dim]- {item}[/]")


def _show(result: AnalysisResult) -> None:
    console.print(Panel.fit(
        f"Run [bold]{result.run_id}[/] | {result.prd_name} | mode {result.mode} | memory "
        f"{'on' if result.memory_enabled else 'OFF'}\n{len(result.requirements)} requirements | "
        f"[bold]{len(result.final_test_cases)} final test cases[/] | {len(result.gaps)} gaps "
        f"({sum(g.status == 'Resolved' for g in result.gaps)} resolved, {len(result.open_gaps)} for the product owner)",
        title="PRD analysis"))
    t = Table("Round", "Added", "Updated", "Merged", "Gaps", "Actionable", "Checklist coverage", title="Rounds")
    for r in result.rounds:
        t.add_row(str(r.round), str(r.test_cases_added), str(r.test_cases_updated), str(r.test_cases_merged),
                  str(r.gaps_found), str(r.gaps_actionable), f"{r.coverage_pct}%")
    console.print(t)
    t = Table("Gap", "Req", "Category", "Missing scenario", "Status", title="Coverage gaps (Agent 2)")
    for g in result.gaps:
        t.add_row(g.id, g.req_id, g.category, g.missing_scenario[:70],
                  g.status + (f" -> {', '.join(g.resolved_by)}" if g.resolved_by else ""))
    console.print(t)
    t = Table("ID", "Req", "Title", "Type", "Priority", "Origin", title="Final consolidated test cases")
    for tc in result.final_test_cases:
        t.add_row(tc.id, ", ".join([tc.req_id, *tc.also_covers]), tc.title[:55], tc.test_type, tc.priority,
                  tc.origin.replace("Agent 1 - ", ""))
    console.print(t)
    for line in result.memory_insights:
        console.print(f"[magenta]memory:[/] {line}")
    console.print(f"\nReport: {result.report_path}\nTrace:  {result.trace_path}")


def _run(prd: Path | None, text: str | None, offline: bool, no_memory: bool, rounds: int, quiet: bool = False
         ) -> AnalysisResult:
    overrides: dict[str, Any] = {"taas_feedback_rounds": rounds}
    if offline:
        overrides["taas_offline"] = True
    orch = Orchestrator(get_settings(**overrides), on_event=None if quiet else _event, use_memory=not no_memory)
    return orch.run(path=prd, text=text)


@app.command()
def analyze(
    prd: Path | None = typer.Argument(None, help="PRD file: .pdf, .docx, .doc, .txt or .md"),
    text: str | None = typer.Option(None, "--text", "-t", help="Requirements typed as text instead of a file"),
    offline: bool = typer.Option(False, help="Rule-based agents only (no Claude API calls)"),
    no_memory: bool = typer.Option(False, "--no-memory", help="Run without long-term memory"),
    rounds: int = typer.Option(2, help="Max feedback rounds Agent 2 -> Agent 1"),
    export: str | None = typer.Option(None, help="xlsx | csv | json"),
    out: Path | None = typer.Option(None, help="Export file path"),
) -> None:
    """Analyse a PRD: requirements -> test cases -> coverage gaps -> fixes -> final test cases."""
    logging.basicConfig(level=logging.WARNING)
    try:
        result = _run(prd, text, offline, no_memory, rounds)
    except DocumentError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(2) from exc
    _show(result)
    if export:
        data = {"xlsx": exporter.to_excel_bytes, "csv": exporter.to_csv_bytes, "json": exporter.to_json_bytes}[export](
            result)
        target = out or Path(f"test_cases_run_{result.run_id}.{export}")
        target.write_bytes(data)
        console.print(f"Exported: {target}")


@app.command()
def demo(prd: Path = typer.Argument(..., help="PRD file"), runs: int = 2, offline: bool = False) -> None:
    """Show memory at work: analyse the same PRD several times, then once without memory."""
    for _ in range(runs):
        r = _run(prd, None, offline, False, 2, quiet=True)
        first = r.rounds[0]
        console.print(f"run {r.run_id}: Agent 1 first pass {first.test_cases_added} test cases -> Agent 2 found "
                      f"[bold]{first.gaps_actionable}[/] actionable gaps (checklist coverage {first.coverage_pct}%)"
                      f" -> final {len(r.final_test_cases)} test cases")
        for lesson in r.lessons_applied:
            console.print(f"   [magenta]lesson applied:[/] {lesson}")
    r = _run(prd, None, offline, True, 2, quiet=True)
    console.rule("Same PRD without long-term memory")
    console.print(f"Agent 1 first pass {r.rounds[0].test_cases_added} test cases -> Agent 2 found "
                  f"[bold]{r.rounds[0].gaps_actionable}[/] actionable gaps (no lessons to apply)")


@app.command()
def report(run_id: int) -> None:
    """Print the markdown report of a run."""
    path = get_settings().reports_dir / f"run_{run_id}.md"
    if not path.exists():
        console.print(f"[red]No report for run {run_id}[/]")
        raise typer.Exit(1)
    console.print(path.read_text(encoding="utf-8"))


@memory_app.command("show")
def memory_show() -> None:
    """Past runs and the lessons Agent 1 has learned."""
    mem = LongTermMemory(get_settings().db_path)
    t = Table("Run", "PRD", "Mode", "Reqs", "Agent 1 first pass", "Round-1 gaps", "Final TCs", "Open", title="Runs")
    for r in mem.finished_runs():
        t.add_row(str(r["id"]), r["prd_name"], r["mode"], str(r["requirements"]), str(r["initial_test_cases"]),
                  str(r["round1_gaps"]), str(r["final_test_cases"]), str(r["open_gaps"]))
    console.print(t)
    memory_lessons()


@memory_app.command("lessons")
def memory_lessons() -> None:
    """Gap categories Agent 2 found in Agent 1's first pass - applied up front in the next run."""
    lessons = LongTermMemory(get_settings().db_path).lessons()
    if not lessons:
        console.print("No lessons yet.")
    for cat, n in sorted(lessons.items()):
        console.print(f"[magenta]{cat}[/] found in {n} run(s)")


@memory_app.command("compare")
def compare(run_a: int, run_b: int) -> None:
    """Before/after: how memory changed Agent 1's first pass and Agent 2's findings."""
    try:
        console.print_json(json.dumps(LongTermMemory(get_settings().db_path).compare_runs(run_a, run_b), default=str))
    except ValueError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from exc


@memory_app.command("reset")
def memory_reset(yes: bool = typer.Option(False, "--yes")) -> None:
    """Delete all runs from long-term memory."""
    if not yes and not typer.confirm("Delete all stored runs?"):
        raise typer.Exit(0)
    LongTermMemory(get_settings().db_path).reset()
    console.print("Long-term memory cleared.")


if __name__ == "__main__":
    app()
