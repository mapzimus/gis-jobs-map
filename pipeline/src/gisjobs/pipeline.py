"""Pipeline orchestrator + CLI entrypoint (``gisjobs``).

Flow: discover -> resolve -> extract -> geocode -> score -> export.

Run::

    uv run gisjobs refresh --limit 50
"""

from __future__ import annotations

import argparse

from dotenv import load_dotenv


def refresh(limit: int = 50) -> None:
    """Run the full pipeline and write the data files.

    Wire the stages together once the modules are implemented:
    ``discover(limit)`` -> ``resolve(...)`` -> ``extract(...)`` ->
    ``geocode.normalize_location(...)`` -> ``score.score_job(...)`` ->
    ``export(...)``.
    """
    raise NotImplementedError("Build on brontosaurus — see PLAN.md, Phase B.")


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(prog="gisjobs", description="GIS Jobs Atlas pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    p_refresh = sub.add_parser("refresh", help="Scrape, enrich, score, and export jobs")
    p_refresh.add_argument("--limit", type=int, default=50, help="Max postings to process")
    args = parser.parse_args()

    if args.command == "refresh":
        refresh(limit=args.limit)


if __name__ == "__main__":
    main()
