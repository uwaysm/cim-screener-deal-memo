"""Offline command line interface for individual documents and batches."""

import argparse
from pathlib import Path

from .criteria import load_criteria
from .export import pdf, workbook
from .extract import Deal, display, extract, label
from .ingest import read_pages
from .memo import render, screen


def print_metrics(deal: Deal) -> None:
    print(f"\n{deal.name}")
    for key, fact in deal.facts.items():
        print(
            f"{label(key)}  {display(key, fact.value)} (p.{fact.page}, {fact.confidence})"
        )


def main() -> None:
    parser = argparse.ArgumentParser(prog="cim-screener")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("extract", "screen", "batch"):
        sub = commands.add_parser(name)
        sub.add_argument(
            "--dir" if name == "batch" else "--cim", type=Path, required=True
        )
        if name != "extract":
            sub.add_argument("--criteria", type=Path, required=True)
            sub.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "extract":
            print_metrics(extract(read_pages(args.cim.name, args.cim.read_bytes())))
            return
        rules = load_criteria(args.criteria)
        if args.command == "batch":
            files = sorted(
                p
                for p in args.dir.iterdir()
                if p.is_file()
                and p.suffix.lower() in {".md", ".pdf", ".txt"}
                and p.stem.lower() != "readme"
            )
            if not files:
                parser.error("No supported documents in directory")
            if args.out.suffix.lower() != ".xlsx":
                parser.error("Batch output must be an .xlsx file")
        else:
            files = [args.cim]
        results = []
        for path in files:
            result = screen(path.name, path.read_bytes(), rules)
            results.append(result)
            print_metrics(result.deal)
            print(render(result))
        args.out.parent.mkdir(exist_ok=True, parents=True)
        if args.command == "screen":
            memo = Path(f"{args.out}.md")
            memo.write_text(render(result), encoding="utf-8")
            Path(f"{args.out}.pdf").write_bytes(pdf(result))
            print(f"Memo saved to {memo}")
            output = Path(f"{args.out}.xlsx")
        else:
            output = args.out
        output.write_bytes(workbook(results))
        print(f"Workbook saved to {output}")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
