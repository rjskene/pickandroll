"""Basketball Monster's weekly export for the tests (#556): the sheet's columns with made-up
numbers and injury texts, as text in a file of the sheet's name (:func:`reads_text` reads it)."""

from __future__ import annotations

import os
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

import pandas as pd

from pickandroll.sources.bbm import parse

HEAD = "Name,Team,Pos,Inj,g,m,p,3,r,a,s,b,fg%,fga,ft%,fta,to"


def reads_text(monkeypatch) -> None:
    """Read a sheet written by :func:`weekly_export` (nothing here can write a real one)."""
    monkeypatch.setattr(parse, "read_bbm_export", lambda path: pd.read_csv(path))


def weekly_export(
    data_dir: Path,
    rows: Iterable[tuple[str, str, str, str | None]],
    name: str = "bbm_week_this_20261021-1101.xls",
    at: datetime | None = None,
) -> Path:
    """An export of ``(name, team, position, injury text)`` pulled ``at`` (None: now)."""
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / name
    lines = [
        f'{n},{t},{p},"{inj or ""}",2,60,30,4,10,6,2,1,0.5,20,0.8,6,4' for n, t, p, inj in rows
    ]
    path.write_text("\n".join([HEAD, *lines]) + "\n")
    if at is not None:
        os.utime(path, (at.timestamp(), at.timestamp()))
    return path
