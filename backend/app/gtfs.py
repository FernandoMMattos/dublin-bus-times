import csv
import io
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


def read_table(feed: Path, name: str) -> Iterator[dict[str, str]]:
    with zipfile.ZipFile(feed) as archive, archive.open(f"{name}.txt") as raw:
        text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
        yield from csv.DictReader(text)


@dataclass(frozen=True)
class Stop:
    id: str
    code: str
    name: str


def find_stops(feed: Path, query: str) -> list[Stop]:
    query = query.strip().lower()
    return [
        Stop(id=row["stop_id"], code=row.get("stop_code", ""), name=row["stop_name"])
        for row in read_table(feed, "stops")
        if query == row.get("stop_code", "") or query in row["stop_name"].lower()
    ]
