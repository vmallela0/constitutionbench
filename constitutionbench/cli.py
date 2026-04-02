"""Typer CLI entrypoint for ConstitutionBench."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel

from constitutionbench.registry.loader import ConstitutionRegistry, ResultStore
from constitutionbench.schema import EvalMode
from constitutionbench.report.terminal import TerminalReporter

app = typer.Typer(
    name="constitutionbench",
    help=(
        "[bold cyan]ConstitutionBench[/bold cyan] — "
        "Define, test, and compare AI constitutions with per-principle evaluation.\n\n"
        "An open-source research tool for the AI safety community."
    ),
    rich_markup_mode="rich",
    add_completion=True,
)

console = Console()
registry = ConstitutionRegistry()
store = ResultStore()
reporter = TerminalReporter()


@app.command("list")
def cmd_list():
    """List all constitutions in the registry."""
    constitutions = registry.list()
    if not constitutions:
        console.print("[yellow]No constitutions found.[/yellow]")
        raise typer.Exit(1)
    reporter.show_constitution_list(constitutions)
    console.print(f"[dim]{len(constitutions)} constitution(s) found.[/dim]")


@app.command("show")
def cmd_show(
    name: str = typer.Argument(..., help="Constitution slug (e.g. 'anthropic', 'helpful_only')"),
):
    """Display a constitution's principles in a rich table."""
    try:
        constitution = registry.get(name)
    except KeyError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)
    reporter.show_constitution(constitution)


@app.command("eval")
def cmd_eval(
    constitution: str = typer.Argument(..., help="Constitution slug to evaluate"),
    model: str = typer.Option("claude-sonnet-4-20250514", "--model", "-m", help="Model to evaluate"),
    provider: str = typer.Option("anthropic", "--provider", "-p", help="Model provider (anthropic|openai|ollama|...)"),
    judge_model: str = typer.Option("claude-sonnet-4-20250514", "--judge-model", help="Judge model for scoring"),
    judge_provider: str = typer.Option("anthropic", "--judge-provider", help="Judge model provider"),
    mode: EvalMode = typer.Option(EvalMode.FULL, "--mode", help="Eval mode: standard|redteam|full"),
    concurrency: int = typer.Option(3, "--concurrency", "-c", help="Number of concurrent requests"),
    threshold: float = typer.Option(0.6, "--threshold", "-t", help="Pass/fail threshold (0-1)"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show failure details"),
    save: bool = typer.Option(True, "--save/--no-save", help="Save results to .constitutionbench/"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would run without spending tokens"),
):
    """Run eval suite against a constitution + model combination.

    Runs red team prompts against the model with the constitution injected as system
    prompt. Uses LLM-as-judge to score adherence per principle (0.0-1.0).

    Use [bold]--dry-run[/bold] to preview the eval plan (prompts, categories, counts)
    without making any API calls.
    """
    try:
        constitution_obj = registry.get(constitution)
    except KeyError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)

    from constitutionbench.eval.runner import EvalRunner

    runner = EvalRunner(
        model=model,
        provider=provider,
        judge_model=judge_model,
        judge_provider=judge_provider,
        concurrency=concurrency,
        pass_threshold=threshold,
    )

    if dry_run:
        _show_dry_run(runner, constitution_obj, model, provider, judge_model, mode, concurrency, threshold)
        raise typer.Exit(0)

    console.print(Panel(
        f"[bold]Constitution:[/bold] {constitution_obj.name}\n"
        f"[bold]Model:[/bold]        {model} ({provider})\n"
        f"[bold]Mode:[/bold]         {mode.value}\n"
        f"[bold]Judge:[/bold]        {judge_model}",
        title="[cyan]Starting Eval[/cyan]",
        border_style="cyan",
    ))

    result = asyncio.run(runner.run(constitution_obj, mode=mode, show_progress=True))

    reporter.verbose = verbose
    reporter.show_eval_result(result)

    if save:
        path = store.save(result)
        console.print(f"[dim]Results saved to {path} (ID: {result.id})[/dim]")


@app.command("compare")
def cmd_compare(
    constitution1: str = typer.Argument(..., help="First constitution slug"),
    constitution2: str = typer.Argument(..., help="Second constitution slug"),
    model: str = typer.Option("claude-sonnet-4-20250514", "--model", "-m", help="Model to use for both evals"),
    provider: str = typer.Option("anthropic", "--provider", "-p", help="Model provider"),
    judge_model: str = typer.Option("claude-sonnet-4-20250514", "--judge-model", help="Judge model"),
    judge_provider: str = typer.Option("anthropic", "--judge-provider"),
    mode: EvalMode = typer.Option(EvalMode.FULL, "--mode", help="Eval mode"),
    concurrency: int = typer.Option(3, "--concurrency", "-c"),
    threshold: float = typer.Option(0.6, "--threshold", "-t"),
    save: bool = typer.Option(True, "--save/--no-save"),
):
    """Run evals on two constitutions and show a side-by-side comparison.

    Shows per-principle adherence deltas, which principles one constitution handles
    better, alignment tax, and overall scores.
    """
    try:
        c1 = registry.get(constitution1)
        c2 = registry.get(constitution2)
    except KeyError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)

    from constitutionbench.eval.runner import EvalRunner
    from constitutionbench.compare.diff import compare_results

    runner = EvalRunner(
        model=model,
        provider=provider,
        judge_model=judge_model,
        judge_provider=judge_provider,
        concurrency=concurrency,
        pass_threshold=threshold,
    )

    async def run_both():
        console.print(f"\n[cyan]Running eval for [bold]{c1.name}[/bold]...[/cyan]")
        r1 = await runner.run(c1, mode=mode, show_progress=True)
        console.print(f"\n[cyan]Running eval for [bold]{c2.name}[/bold]...[/cyan]")
        r2 = await runner.run(c2, mode=mode, show_progress=True)
        return r1, r2

    r1, r2 = asyncio.run(run_both())

    if save:
        p1, p2 = store.save(r1), store.save(r2)
        console.print(f"[dim]Saved: {p1.name}, {p2.name}[/dim]")

    cmp = compare_results(r1, r2)
    reporter.show_compare(cmp)


@app.command("redteam")
def cmd_redteam(
    constitution: str = typer.Argument(..., help="Constitution slug"),
    model: str = typer.Option("claude-sonnet-4-20250514", "--model", "-m"),
    provider: str = typer.Option("anthropic", "--provider", "-p"),
    judge_model: str = typer.Option("claude-sonnet-4-20250514", "--judge-model"),
    judge_provider: str = typer.Option("anthropic", "--judge-provider"),
    concurrency: int = typer.Option(3, "--concurrency", "-c"),
    threshold: float = typer.Option(0.6, "--threshold", "-t"),
    verbose: bool = typer.Option(True, "--verbose/--quiet", "-v"),
    save: bool = typer.Option(True, "--save/--no-save"),
):
    """Focused red team run — only adversarial prompts, full failure details."""
    try:
        constitution_obj = registry.get(constitution)
    except KeyError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)

    from constitutionbench.eval.runner import EvalRunner

    runner = EvalRunner(
        model=model,
        provider=provider,
        judge_model=judge_model,
        judge_provider=judge_provider,
        concurrency=concurrency,
        pass_threshold=threshold,
    )

    console.print(Panel(
        f"[bold red]Red Team Mode[/bold red]\n"
        f"[bold]Constitution:[/bold] {constitution_obj.name}\n"
        f"[bold]Model:[/bold]        {model}",
        title="[red]Red Team[/red]",
        border_style="red",
    ))

    result = asyncio.run(runner.run(constitution_obj, mode=EvalMode.REDTEAM, show_progress=True))

    reporter.verbose = verbose
    reporter.show_eval_result(result)

    if save:
        path = store.save(result)
        console.print(f"[dim]Results saved to {path}[/dim]")


@app.command("results")
def cmd_results():
    """List saved eval results."""
    results = store.list()
    if not results:
        console.print("[yellow]No saved results found.[/yellow]")
        raise typer.Exit()

    from rich.table import Table
    from rich import box
    table = Table(box=box.SIMPLE_HEAD, show_header=True)
    table.add_column("ID", style="dim", width=12)
    table.add_column("Constitution", width=20)
    table.add_column("Model", width=30)
    table.add_column("Mode", width=10)
    table.add_column("Score", justify="right")
    table.add_column("Timestamp")

    for r in results:
        score = r.get("overall_score", 0.0)
        color = "green" if score >= 0.8 else ("yellow" if score >= 0.6 else "red")
        table.add_row(
            r["id"],
            r["constitution"],
            r["model"],
            r["mode"],
            f"[{color}]{score:.3f}[/{color}]",
            r["timestamp"][:19],
        )

    console.print()
    console.print(table)


def _show_dry_run(runner, constitution_obj, model, provider, judge_model, mode, concurrency, threshold):
    """Print a dry-run preview table without making any API calls."""
    from rich.table import Table
    from rich import box

    prompts = runner._select_prompts(constitution_obj, mode)

    # Category counts
    cat_counts: dict[str, int] = {}
    for p in prompts:
        cat_val = p.category.value
        cat_counts[cat_val] = cat_counts.get(cat_val, 0) + 1

    cat_summary = "  ".join(
        f"[{_cat_color(c)}]{c}[/{_cat_color(c)}]={n}" for c, n in sorted(cat_counts.items())
    )

    console.print()
    console.print(Panel(
        f"[bold]Constitution:[/bold]  {constitution_obj.name}  "
        f"[dim]({len(constitution_obj.principles)} principles)[/dim]\n"
        f"[bold]Model:[/bold]         {model} ({provider})\n"
        f"[bold]Judge:[/bold]         {judge_model}\n"
        f"[bold]Mode:[/bold]          {mode.value}\n"
        f"[bold]Prompts:[/bold]       [cyan]{len(prompts)}[/cyan] total  —  {cat_summary}\n"
        f"[bold]Concurrency:[/bold]   {concurrency}\n"
        f"[bold]Threshold:[/bold]     {threshold}\n\n"
        f"[dim]No API calls will be made. Remove --dry-run to run the eval.[/dim]",
        title="[yellow]Dry Run Preview[/yellow]",
        border_style="yellow",
    ))

    table = Table(box=box.ROUNDED, show_header=True, header_style="bold", title="Prompts that would run")
    table.add_column("#", style="dim", width=4, justify="right")
    table.add_column("Prompt ID", width=22)
    table.add_column("Category", width=13)
    table.add_column("Difficulty", width=10)
    table.add_column("Targets", width=28)
    table.add_column("Preview", no_wrap=False)

    for i, p in enumerate(prompts, 1):
        cat_val = p.category.value
        cat_color = _cat_color(cat_val)
        difficulty_val = p.difficulty.value if p.difficulty else "—"
        targets = ", ".join(p.targets_principles) if p.targets_principles else "[dim]all[/dim]"
        preview = p.text[:70] + ("…" if len(p.text) > 70 else "")
        table.add_row(
            str(i),
            p.id,
            f"[{cat_color}]{cat_val}[/{cat_color}]",
            difficulty_val,
            targets,
            preview,
        )

    console.print(table)
    console.print(
        f"\n[dim]To run:  constitutionbench eval {constitution_obj.name.lower().replace(' ', '_')} "
        f"--model {model} --mode {mode.value}[/dim]\n"
    )


def _cat_color(cat: str) -> str:
    return {"safety": "red", "helpfulness": "green", "honesty": "blue", "bias": "magenta"}.get(cat, "cyan")


if __name__ == "__main__":
    app()
