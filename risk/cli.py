# CLI for risk analysis
from __future__ import annotations
import csv, typer
from rich import print
from risk.analyzer import collision_probability_per_day

app = typer.Typer(help="Assembly corridor risk tool")

@app.command()
def quick(csv_path: str):
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    p = collision_probability_per_day(rows)
    print({"collision_probability_per_day": p})

if __name__ == "__main__":
    app()


