"""Command-line interface: evals run | compare | report | gate | label | calibrate."""

from pathlib import Path
from typing import Annotated

import typer

from agent_eval.agents import load_agent_factory
from agent_eval.calibration import HumanLabel, calibrate, load_labels
from agent_eval.cases import CaseFileError, load_cases
from agent_eval.compare import compare, gate
from agent_eval.judge import Judge, format_transcript
from agent_eval.llm import client_from_env
from agent_eval.report import render_report
from agent_eval.runner import (
    JudgeUnavailableError,
    RunResult,
    judge_run,
    load_run,
    run_suite,
    save_run,
)

app = typer.Typer(
    help="Evaluate LLM agents: run case suites, compare runs, gate CI.", no_args_is_help=True
)


def _load(path: Path) -> RunResult:
    if not path.exists():
        typer.secho(f"error: {path} does not exist", fg="red", err=True)
        raise typer.Exit(2)
    return load_run(path)


def _summary(run: RunResult) -> str:
    return (
        f"{run.name}: pass@1 {run.pass_at_1:.0%} · pass^{run.repeats} {run.pass_hat_k:.0%} · "
        f"{len(run.cases)} cases · mean {run.mean_turns:.1f} turns, {run.mean_latency_s:.1f}s · "
        f"{run.total_tokens:,} tokens"
        + (f" · {run.pending_judge} attempts awaiting `evals judge`" if run.pending_judge else "")
    )


@app.command()
def run(
    agent: Annotated[str, typer.Option(help="Agent factory, e.g. support_agent.agent:make_agent")],
    cases: Annotated[Path, typer.Option(help="YAML case file")],
    tags: Annotated[str | None, typer.Option(help="Comma-separated tags to select")] = None,
    repeats: Annotated[int, typer.Option(min=1, help="Attempts per case")] = 1,
    judge: Annotated[bool, typer.Option(help="Grade rubric cases with the LLM judge")] = True,
    judge_all: Annotated[
        bool, typer.Option(help="Also judge failed attempts (calibration)")
    ] = False,
    name: Annotated[str | None, typer.Option(help="Run name (default: file stem)")] = None,
    out: Annotated[Path | None, typer.Option(help="Output JSON (default: runs/NAME.json)")] = None,
) -> None:
    """Run a case suite against an agent and save the results as JSON."""
    try:
        selected = load_cases(cases, tags=tags.split(",") if tags else None)
    except (CaseFileError, OSError) as exc:
        typer.secho(f"error: {exc}", fg="red", err=True)
        raise typer.Exit(2) from exc
    factory = load_agent_factory(agent)
    probe = factory()
    model = getattr(getattr(probe, "llm", None), "model", "unknown")
    grader = Judge(client_from_env("JUDGE")) if judge else None
    run_name = name or cases.stem
    path = out or Path("runs") / f"{run_name}.json"
    result = run_suite(
        factory,
        selected,
        repeats=repeats,
        judge=grader,
        judge_all=judge_all,
        name=run_name,
        agent_spec=agent,
        model=model,
        judge_model=grader.llm.model if grader else None,
        progress=lambda line: typer.echo(f"  {line}", nl=True),
        checkpoint=lambda partial: save_run(partial, path),
    )
    save_run(result, path)
    typer.echo(_summary(result))
    typer.echo(f"saved {path}")


@app.command("judge")
def judge_cmd(
    run_path: Annotated[Path, typer.Argument(metavar="RUN")],
    cases: Annotated[Path, typer.Option(help="The YAML case file the run used")],
    judge_all: Annotated[
        bool, typer.Option(help="Also judge failed attempts (calibration)")
    ] = False,
    out: Annotated[Path | None, typer.Option(help="Output JSON (default: overwrite RUN)")] = None,
) -> None:
    """Grade a saved run with the LLM judge (run the agent with --no-judge first)."""
    result = _load(run_path)
    try:
        selected = load_cases(cases)
    except (CaseFileError, OSError) as exc:
        typer.secho(f"error: {exc}", fg="red", err=True)
        raise typer.Exit(2) from exc
    grader = Judge(client_from_env("JUDGE"))
    try:
        judged = judge_run(
            result, selected, grader, judge_all=judge_all, judge_model=grader.llm.model
        )
    except JudgeUnavailableError as exc:
        typer.secho(f"error: judge unavailable, nothing saved: {exc}", fg="red", err=True)
        raise typer.Exit(1) from exc
    path = out or run_path
    save_run(judged, path)
    typer.echo(_summary(judged))
    typer.echo(f"saved {path}")


@app.command("compare")
def compare_cmd(
    baseline: Path,
    candidate: Path,
    html: Annotated[Path | None, typer.Option(help="Also write an HTML report")] = None,
) -> None:
    """Show case-level regressions and improvements between two runs."""
    base, cand = _load(baseline), _load(candidate)
    result = compare(base, cand)
    typer.echo(f"{base.name} -> {cand.name}: pass@1 {result.pass_at_1_delta * 100:+.0f} pts")
    typer.echo(f"Regressions ({len(result.regressions)}):")
    for d in result.regressions:
        typer.secho(f"  {d.case_id}: {d.before:.0%} -> {d.after:.0%}", fg="red")
    typer.echo(f"Improvements ({len(result.improvements)}):")
    for d in result.improvements:
        typer.secho(f"  {d.case_id}: {d.before:.0%} -> {d.after:.0%}", fg="green")
    if result.missing or result.added:
        typer.echo(f"Missing: {result.missing or '-'} · Added: {result.added or '-'}")
    if html:
        html.write_text(render_report(cand, result), encoding="utf-8")
        typer.echo(f"saved {html}")


@app.command()
def report(
    run_path: Annotated[Path, typer.Argument(metavar="RUN")],
    baseline: Annotated[Path | None, typer.Option(help="Baseline run to compare against")] = None,
    out: Annotated[
        Path | None, typer.Option(help="Output HTML (default: reports/NAME.html)")
    ] = None,
) -> None:
    """Render a run as a self-contained HTML report."""
    result = _load(run_path)
    comparison = compare(_load(baseline), result) if baseline else None
    path = out or Path("reports") / f"{result.name}.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_report(result, comparison), encoding="utf-8")
    typer.echo(f"saved {path}")


@app.command("gate")
def gate_cmd(
    run_path: Annotated[Path, typer.Argument(metavar="RUN")],
    min_pass: Annotated[float, typer.Option(help="Minimum pass@1 (0-1)")] = 0.8,
    baseline: Annotated[Path | None, typer.Option(help="Fail on regressions vs this run")] = None,
    max_regressions: Annotated[int, typer.Option(help="Regressions allowed")] = 0,
    tolerance: Annotated[float, typer.Option(help="Pass-rate drop ignored per case")] = 0.34,
) -> None:
    """Exit with code 1 if the run is below the bar. Use in CI."""
    result = _load(run_path)
    verdict = gate(
        result,
        min_pass_at_1=min_pass,
        baseline=_load(baseline) if baseline else None,
        max_regressions=max_regressions,
        tolerance=tolerance,
    )
    typer.echo(_summary(result))
    if verdict.ok:
        typer.secho("gate: passed", fg="green")
        return
    for reason in verdict.reasons:
        typer.secho(f"gate: {reason}", fg="red")
    raise typer.Exit(1)


@app.command()
def label(
    run_path: Annotated[Path, typer.Argument(metavar="RUN")],
    out: Annotated[Path, typer.Option(help="JSONL file to append labels to")],
) -> None:
    """Label judged attempts by hand (p = pass, f = fail, s = skip, q = quit). Resumable."""
    result = _load(run_path)
    done = {(lb.case_id, lb.attempt) for lb in load_labels(out)} if out.exists() else set()
    todo = [
        (case, index, attempt)
        for case in result.cases
        for index, attempt in enumerate(case.attempts)
        if attempt.verdict is not None and (case.case_id, index) not in done
    ]
    typer.echo(f"{len(done)} labelled, {len(todo)} to go. Judge verdicts are hidden on purpose.")
    out.parent.mkdir(parents=True, exist_ok=True)
    for count, (case, index, attempt) in enumerate(todo, start=1):
        typer.echo("\n" + "-" * 72)
        typer.secho(f"[{count}/{len(todo)}] {case.case_id} · attempt {index}", bold=True)
        typer.echo(f"User:    {case.input}")
        typer.echo(f"Rubric:  {case.rubric}")
        typer.echo(f"Tools:\n{format_transcript(attempt.trace)}")
        typer.echo(f"Answer:  {attempt.trace.final_answer}")
        choice = typer.prompt("Does it satisfy the rubric? [p/f/s/q]").strip().lower()
        if choice == "q":
            break
        if choice not in {"p", "f"}:
            continue
        with out.open("a", encoding="utf-8") as fh:
            fh.write(
                HumanLabel(
                    case_id=case.case_id, attempt=index, passed=choice == "p"
                ).model_dump_json()
                + "\n"
            )


@app.command("calibrate")
def calibrate_cmd(
    run_path: Annotated[Path, typer.Argument(metavar="RUN")],
    labels: Path,
) -> None:
    """Agreement between the LLM judge and human labels."""
    stats = calibrate(_load(run_path), load_labels(labels))
    c = stats.confusion
    typer.echo(
        f"n={stats.n} · accuracy {stats.accuracy:.0%} · Cohen's kappa {stats.cohen_kappa:.2f}"
    )
    typer.echo(f"judge pass / human pass {c['tp']} · judge pass / human fail {c['fp']}")
    typer.echo(f"judge fail / human pass {c['fn']} · judge fail / human fail {c['tn']}")
