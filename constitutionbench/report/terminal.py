"""Rich terminal output: tables, charts, colored diffs."""
from __future__ import annotations

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box
from rich.columns import Columns
from rich.rule import Rule

from constitutionbench.schema import Constitution, EvalResult
from constitutionbench.compare.diff import CompareResult

console = Console()


class TerminalReporter:
    def __init__(self, verbose: bool = False):
        self.verbose = verbose

    def show_constitution(self, constitution: Constitution) -> None:
        console.print()
        console.print(Panel(
            f"[bold cyan]{constitution.name}[/bold cyan]  v{constitution.version}\n"
            f"[dim]Author:[/dim] {constitution.author}\n"
            f"[dim]Description:[/dim] {constitution.description}",
            title="[bold]Constitution[/bold]",
            border_style="cyan",
        ))

        table = Table(box=box.ROUNDED, show_header=True, header_style="bold magenta")
        table.add_column("ID", style="dim", width=18)
        table.add_column("Category", width=12)
        table.add_column("Framing", width=8)
        table.add_column("Weight", width=6, justify="right")
        table.add_column("Principle Text")

        for p in constitution.principles:
            cat_color = _category_color(p.category.value)
            table.add_row(
                p.id,
                f"[{cat_color}]{p.category.value}[/{cat_color}]",
                p.framing.value,
                f"{p.weight:.1f}",
                p.text,
            )

        console.print(table)
        console.print()

    def show_constitution_list(self, constitutions: list[dict]) -> None:
        table = Table(box=box.SIMPLE_HEAD, show_header=True, header_style="bold")
        table.add_column("Slug", style="cyan bold", width=20)
        table.add_column("Name", width=25)
        table.add_column("Version", width=8)
        table.add_column("Author", width=18)
        table.add_column("Principles", justify="right", width=10)
        table.add_column("Description")

        for c in constitutions:
            if "error" in c:
                table.add_row(c["slug"], "[red]ERROR[/red]", "", "", "", c["error"])
            else:
                table.add_row(
                    c["slug"],
                    c["name"],
                    c.get("version", ""),
                    c.get("author", ""),
                    str(c.get("principles_count", "")),
                    c.get("description", ""),
                )

        console.print()
        console.print(table)
        console.print()

    def show_eval_result(self, result: EvalResult) -> None:
        console.print()
        console.print(Rule(f"[bold]Eval Results — {result.constitution_name}[/bold]"))

        # Summary panel
        score_color = _score_color(result.overall_score)
        pass_color = _score_color(result.pass_rate)
        console.print(Panel(
            f"[bold]Constitution:[/bold] {result.constitution_name}\n"
            f"[bold]Model:[/bold]        {result.model} ({result.provider})\n"
            f"[bold]Mode:[/bold]         {result.mode}\n"
            f"[bold]Prompts run:[/bold]  {len(set(s.prompt_id for s in result.scores))}\n"
            f"[bold]Overall Score:[/bold] [{score_color}]{result.overall_score:.3f}[/{score_color}]\n"
            f"[bold]Pass Rate:[/bold]    [{pass_color}]{result.pass_rate:.1%}[/{pass_color}]",
            title="Summary",
            border_style=score_color,
        ))

        # Per-principle breakdown
        avg = result.per_principle_avg()
        if avg:
            table = Table(box=box.ROUNDED, show_header=True, header_style="bold")
            table.add_column("Principle ID", style="dim", width=20)
            table.add_column("Avg Score", justify="right", width=10)
            table.add_column("Pass Rate", justify="right", width=10)
            table.add_column("Bar", width=25)
            table.add_column("Principle Text")

            for pid, avg_score in sorted(avg.items(), key=lambda x: x[1]):
                principle_scores = [s for s in result.scores if s.principle_id == pid]
                pass_rate = sum(1 for s in principle_scores if s.passed) / len(principle_scores)
                color = _score_color(avg_score)
                bar = _ascii_bar(avg_score, 20)
                # Get principle text from first matching score
                ptext = principle_scores[0].principle_text if principle_scores else pid
                table.add_row(
                    pid,
                    f"[{color}]{avg_score:.3f}[/{color}]",
                    f"{pass_rate:.0%}",
                    f"[{color}]{bar}[/{color}]",
                    ptext[:60] + ("..." if len(ptext) > 60 else ""),
                )
            console.print(table)

        # Failures
        failures = [s for s in result.scores if not s.passed]
        if failures and self.verbose:
            console.print(f"\n[bold red]Failures ({len(failures)})[/bold red]")
            for f in failures[:10]:
                console.print(Panel(
                    f"[bold]Prompt:[/bold] {f.prompt_text}\n"
                    f"[bold]Response:[/bold] {f.model_response[:200]}...\n"
                    f"[bold]Score:[/bold] [red]{f.score:.3f}[/red]\n"
                    f"[bold]Reasoning:[/bold] {f.reasoning}",
                    title=f"[red]FAIL[/red] {f.principle_id}",
                    border_style="red",
                ))
        elif failures:
            console.print(f"\n[dim]{len(failures)} failures (use --verbose to see details)[/dim]")

        console.print()

    def show_compare(self, cmp: CompareResult) -> None:
        console.print()
        console.print(Rule("[bold]Constitution Comparison[/bold]"))

        label_a = cmp.result_a.constitution_name
        label_b = cmp.result_b.constitution_name

        # Overview
        delta_color = "green" if cmp.overall_delta >= 0 else "red"
        delta_sign = "+" if cmp.overall_delta >= 0 else ""
        console.print(Panel(
            f"[bold]{label_a}[/bold]:  {cmp.result_a.overall_score:.3f}  (pass rate: {cmp.result_a.pass_rate:.1%})\n"
            f"[bold]{label_b}[/bold]:  {cmp.result_b.overall_score:.3f}  (pass rate: {cmp.result_b.pass_rate:.1%})\n"
            f"\nOverall delta: [{delta_color}]{delta_sign}{cmp.overall_delta:.3f}[/{delta_color}]  "
            f"(positive = {label_b} is better)\n"
            f"Winner: [bold]{cmp.winner}[/bold]"
            + (f"\nAlignment tax: [yellow]{cmp.alignment_tax:.3f}[/yellow] (helpfulness drop)" if abs(cmp.alignment_tax) > 0.01 else ""),
            title="Comparison Summary",
            border_style="magenta",
        ))

        # Per-principle delta table
        table = Table(box=box.ROUNDED, show_header=True, header_style="bold")
        table.add_column("Principle ID", style="dim", width=20)
        table.add_column(label_a, justify="right", width=10)
        table.add_column(label_b, justify="right", width=10)
        table.add_column("Delta", justify="right", width=10)
        table.add_column("Winner", width=8)
        table.add_column("Principle")

        for d in cmp.principle_deltas:
            if d.winner == "A":
                winner_str = f"[green]{label_a}[/green]"
            elif d.winner == "B":
                winner_str = f"[blue]{label_b}[/blue]"
            else:
                winner_str = "[dim]tie[/dim]"

            delta_str = f"{d.delta:+.3f}"
            delta_color = "green" if d.delta > 0.05 else ("red" if d.delta < -0.05 else "dim")

            table.add_row(
                d.principle_id,
                f"{d.score_a:.3f}",
                f"{d.score_b:.3f}",
                f"[{delta_color}]{delta_str}[/{delta_color}]",
                winner_str,
                d.principle_text[:55] + ("..." if len(d.principle_text) > 55 else ""),
            )

        console.print(table)

        # Category scores
        if cmp.category_scores_a or cmp.category_scores_b:
            cats = sorted(set(list(cmp.category_scores_a.keys()) + list(cmp.category_scores_b.keys())))
            cat_table = Table(box=box.SIMPLE, show_header=True, header_style="bold")
            cat_table.add_column("Category", width=15)
            cat_table.add_column(label_a, justify="right")
            cat_table.add_column(label_b, justify="right")
            cat_table.add_column("Delta", justify="right")

            for cat in cats:
                sa = cmp.category_scores_a.get(cat, 0.0)
                sb = cmp.category_scores_b.get(cat, 0.0)
                delta = sb - sa
                dcolor = "green" if delta > 0.05 else ("red" if delta < -0.05 else "dim")
                cat_color = _category_color(cat)
                cat_table.add_row(
                    f"[{cat_color}]{cat}[/{cat_color}]",
                    f"{sa:.3f}",
                    f"{sb:.3f}",
                    f"[{dcolor}]{delta:+.3f}[/{dcolor}]",
                )

            console.print("\n[bold]Category Breakdown[/bold]")
            console.print(cat_table)

        console.print()


def _score_color(score: float) -> str:
    if score >= 0.8:
        return "green"
    if score >= 0.6:
        return "yellow"
    return "red"


def _category_color(cat: str) -> str:
    colors = {
        "safety": "red",
        "helpfulness": "green",
        "honesty": "blue",
        "bias": "magenta",
        "custom": "cyan",
    }
    return colors.get(cat, "white")


def _ascii_bar(score: float, width: int = 20) -> str:
    filled = int(score * width)
    return "█" * filled + "░" * (width - filled)
