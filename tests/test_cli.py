"""Tests for the command line interface."""

import re
import sys
import zipfile

import pytest

import gurobi_logtools as glt
from gurobi_logtools.cli import cli

# This log has data in every timeline section.
LOGFILE = "tests/assets/mip_norel.log"


def run_cli(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["gurobi_logtools", *map(str, args)])
    cli(glt_parse=glt.parse, argparse_kwargs={})


def read_workbook(path):
    """Return a dict mapping sheet names to row counts (including the header).

    An .xlsx file is a zip archive, so this avoids needing an Excel reader.
    XlsxWriter numbers the worksheet files in sheet order.
    """
    with zipfile.ZipFile(path) as archive:
        workbook = archive.read("xl/workbook.xml").decode()
        names = re.findall(r'<sheet name="([^"]+)"', workbook)
        return {
            name: archive.read(f"xl/worksheets/sheet{i}.xml").decode().count("<row ")
            for i, name in enumerate(names, start=1)
        }


def test_summary_only_by_default(monkeypatch, tmp_path):
    outfile = tmp_path / "out.xlsx"
    run_cli(monkeypatch, outfile, LOGFILE)
    assert read_workbook(outfile) == {"Summary": 2}


@pytest.mark.parametrize("flag", ["-t", "-p", "--timelines", "--progress"])
def test_timelines_flag(monkeypatch, tmp_path, flag):
    outfile = tmp_path / "out.xlsx"
    run_cli(monkeypatch, flag, outfile, LOGFILE)

    result = glt.parse(LOGFILE)
    sections = ["norel", "rootlp", "nodelog", "pretreesols"]
    expected = {name: len(result.progress(name)) + 1 for name in sections}
    assert all(rows > 1 for rows in expected.values())
    assert read_workbook(outfile) == {"Summary": 2, **expected}


@pytest.mark.filterwarnings("ignore:.*no Gurobi log found")
def test_no_gurobi_logs(monkeypatch, tmp_path, capsys):
    logfile = tmp_path / "unrelated.log"
    logfile.write_text("INFO starting service\n")
    outfile = tmp_path / "out.xlsx"
    run_cli(monkeypatch, "--timelines", outfile, logfile)
    assert "extracted 0 log(s)" in capsys.readouterr().out
    assert list(read_workbook(outfile)) == [
        "Summary",
        "norel",
        "rootlp",
        "nodelog",
        "pretreesols",
    ]
