import glob
import os
import shutil
import tempfile
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from pandas.api.types import is_integer_dtype
from pandas.testing import assert_frame_equal, assert_series_equal

import gurobi_logtools as glt

# @pytest.fixture(scope="module")
# def k16x240_summary():
#     """Summary data from API call."""
#     return glt.parse("data/1202-TimeLimit500-k16x240-[0-2].log").summary()


@pytest.fixture(scope="module")
def k16x240_summary():
    """Summary data from API call."""
    return glt.parse("data/1202-*.log").summary()


@pytest.fixture(scope="module")
def k16x240_progress():
    """Progress data from API call."""
    return {
        "norel": glt.parse("data/*.log").progress("norel"),
        "rootlp": glt.parse("data/*.log").progress("rootlp"),
        "nodelog": glt.parse("data/*.log").progress("nodelog"),
        "pretreesols": glt.parse("data/*.log").progress("pretreesols"),
    }


@pytest.fixture(scope="module")
def testlog_summary():
    return glt.parse("tests/assets/*.log", warnings_action="ignore").summary()


@pytest.fixture(scope="module")
def testlog_progress():
    return {
        "norel": glt.parse("tests/assets/*.log", warnings_action="ignore").progress(
            "norel"
        ),
        "rootlp": glt.parse("tests/assets/*.log", warnings_action="ignore").progress(
            "rootlp"
        ),
        "nodelog": glt.parse("tests/assets/*.log", warnings_action="ignore").progress(
            "nodelog"
        ),
        "pretreesols": glt.parse(
            "tests/assets/*.log", warnings_action="ignore"
        ).progress("pretreesols"),
    }


@pytest.fixture(scope="module")
def merged_log():
    with tempfile.NamedTemporaryFile("w", delete=False) as fp:
        for path in sorted(glob.glob("data/1202-TimeLimit500-k16x240-[0-2].log")):
            with open(path) as infile:
                fp.writelines(infile.readlines())
        fp.flush()
        yield fp.name
    Path(fp.name).unlink()


def test_merged_log(merged_log):
    summary = glt.parse(merged_log).summary()
    result = summary[["Seed", "Runtime", "LogFilePath", "LogNumber"]]
    expected = pd.DataFrame(
        [
            {"Seed": 10, "Runtime": 14.08, "LogFilePath": merged_log, "LogNumber": 1},
            {"Seed": 11, "Runtime": 16.91, "LogFilePath": merged_log, "LogNumber": 2},
            {"Seed": 12, "Runtime": 16.98, "LogFilePath": merged_log, "LogNumber": 3},
        ],
    )
    assert_frame_equal(result, expected)


def test_summary(testlog_summary):
    assert len(testlog_summary) == 9
    assert set(testlog_summary.columns).issuperset(
        {"Status", "ObjVal", "ReadingTime", "RelaxObj"},
    )


def test_progress(testlog_progress):
    assert len(testlog_progress) == 4
    assert len(testlog_progress["norel"]) == 19
    assert set(testlog_progress["norel"].columns).issuperset(
        {"Time", "BestBd", "Incumbent"},
    )
    assert len(testlog_progress["rootlp"]) == 467
    assert set(testlog_progress["rootlp"].columns).issuperset(
        {"Iteration", "PInf", "DInf", "PObj", "DObj"},
    )
    assert len(testlog_progress["nodelog"]) == 145
    assert set(testlog_progress["nodelog"].columns).issuperset(
        {"Depth", "IntInf", "Incumbent", "BestBd", "ItPerNode", "ModelFile", "Version"},
    )
    assert len(testlog_progress["pretreesols"]) == 4
    assert set(testlog_progress["pretreesols"].columns).issuperset(
        {"Incumbent", "ModelFile", "Version"},
    )


def test_summary_k16x240(k16x240_summary):
    assert len(k16x240_summary) == 180
    assert set(k16x240_summary.columns).issuperset(
        {"Status", "ObjVal", "ReadingTime", "RelaxObj", "Seed"},
    )


def test_progress_k16x240(k16x240_progress):
    assert len(k16x240_progress) == 4
    assert len(k16x240_progress["norel"]) == 0
    assert len(k16x240_progress["rootlp"]) == 0

    assert set(k16x240_progress["nodelog"].columns).issuperset(
        {"Depth", "IntInf", "Incumbent", "BestBd", "ItPerNode"},
    )
    assert len(k16x240_progress["pretreesols"]) == 360
    assert set(k16x240_progress["pretreesols"].columns).issuperset(
        {"Incumbent", "ModelFile", "Version"},
    )


def test_logfile(k16x240_summary):
    logfiles = k16x240_summary["LogFilePath"]
    assert len(logfiles.unique()) == len(logfiles)
    assert logfiles.str.startswith("data" + os.sep).all()
    assert logfiles.str.endswith(".log").all()
    print(k16x240_summary["LogFile (Parameter)"])
    assert_series_equal(
        k16x240_summary["LogFile (Parameter)"].apply(lambda log: Path("data") / log),
        logfiles.apply(Path),
        check_names=False,
    )
    # log names are stripped of the model name and seed
    log = k16x240_summary["Log"]
    assert log.str.startswith("1202").all()
    assert not log.str.contains("k16x240").any()
    assert not log.str.endswith("-").any()
    assert len(log.unique()) == 18  # different seeds get same label


def test_modelfile(k16x240_summary):
    modelfiles = k16x240_summary["ModelFilePath"]
    assert len(modelfiles.unique()) == 1
    assert k16x240_summary["ModelFile"].eq("k16x240").all()
    assert k16x240_summary["Model"].eq("k16x240").all()


def test_parameters(k16x240_summary):
    seeds = k16x240_summary["Seed"]
    assert is_integer_dtype(seeds)
    assert seeds.notnull().all()
    assert set(seeds.unique()) == set(range(20))
    assert "TimeLimit (Parameter)" in k16x240_summary.columns
    parameters = k16x240_summary[
        [f"{c} (Parameter)" for c in ["TimeLimit", "MIPFocus", "Presolve"]]
    ]
    assert parameters.notnull().all().all()


def test_legacy_api():
    k16x240_summary = glt.get_dataframe(["data/*.log"])
    assert k16x240_summary.shape[0] == 360
    assert set(k16x240_summary.columns).issuperset({"Status", "ObjVal"})


def test_legacy_api_twopattern():
    """Check multiple file patterns can be passed and duplicate files are
    filtered out.
    """
    glass4_summary = glt.get_dataframe(
        [
            "data/1202-TimeLimit300-k16x240-*.log",
            "data/1202-TimeLimit300-k16x240-*.log",
            "data/1202-TimeLimit500-k16x240-*.log",
        ],
    )
    assert glass4_summary.shape[0] == 20
    assert set(glass4_summary.columns).issuperset({"Status", "ObjVal"})


def test_listpattern():
    result = glt.parse(
        [
            "data/1202-TimeLimit300-k16x240-*.log",
            "data/1202-TimeLimit300-k16x240-*.log",
            "data/1202-TimeLimit500-k16x240-*.log",
        ],
    )
    glass4_summary = result.summary()
    assert glass4_summary.shape[0] == 20
    assert set(glass4_summary.columns).issuperset({"Status", "ObjVal"})


def test_gurobipy_logs():
    """API logs differ in some cases: sometimes no model file is read, and
    parameter settings may appear before the header. At the moment this test
    just asserts no errors.
    """
    glt.parse("tests/assets/gurobipy/empty.log", warnings_action="ignore").summary()
    glt.parse("tests/assets/gurobipy/read.log").summary()
    glt.parse("tests/assets/gurobipy/*.log", warnings_action="ignore").summary()


def test_work():
    """Check if work is correctly parsed for different log files."""
    result = glt.parse("tests/assets/*.log", warnings_action="ignore")
    summary = result.summary()

    # Check if work column present
    assert set(summary.columns).issuperset({"Work"})

    # Check if Runtime and Work found
    assert summary["Work"].count() == 8


def test_changed_params():
    result = glt.parse("tests/assets/*.log", warnings_action="ignore")
    summary = result.summary()
    assert set(summary.columns).issuperset({"ChangedParams"})
    assert summary["ChangedParams"].apply(lambda d: isinstance(d, dict)).all()
    assert summary["ChangedParams"].count() == 9


def test_create_label():
    # Test expected workflow for creating custom labels

    def label(row):
        params = row["ChangedParams"]
        if params:
            paramstr = "-".join(
                f"{k}={v}" for k, v in sorted(params.items()) if k != "TimeLimit"
            )
        else:
            paramstr = "Default"
        version = row["Version"].replace(".", "")
        return f"{version}-{paramstr}"

    summary = (
        glt.parse("tests/assets/*.log", warnings_action="ignore")
        .summary()
        .assign(Label=lambda df: df.apply(label, axis="columns"))
    )
    assert set(summary["Label"]) == {
        "950-CrossoverBasis=1-Method=2",
        "950-Method=3",
        "950-Method=0",
        "950-Method=2",
        "912-NoRelHeurWork=60",
        "950-Default",
        "1302-OptimalityTarget=1",
        "950-NonConvex=2",
        "950-Default",
    }


def test_rewrite_filenames():
    # Test workflow for rewriting file names

    with tempfile.TemporaryDirectory() as tempdirname:
        glt.parse(
            "tests/assets/combined/*.log",
            write_to_dir=Path(tempdirname) / "logs",
        )
        split_log_files = sorted(
            Path(tempdirname).joinpath("logs").glob("*.log"),
            key=lambda p: p.name.casefold(),  # needed for cross OS correctness
        )
        expected_names = [
            "912-glass4-0",
            "912-glass4-1",
            "912-glass4-2",
            "912-MIPFocus1-Presolve1-TimeLimit600-glass4-0",
            "912-MIPFocus1-Presolve1-TimeLimit600-glass4-1",
            "912-MIPFocus1-Presolve1-TimeLimit600-glass4-2",
            "912-MIPFocus2-Presolve1-TimeLimit600-glass4-0",
            "912-MIPFocus2-Presolve1-TimeLimit600-glass4-1",
            "912-MIPFocus2-Presolve1-TimeLimit600-glass4-2",
            "912-Presolve1-glass4-0",
            "912-Presolve1-glass4-1",
            "912-Presolve1-glass4-2",
        ]
        assert len(split_log_files) == len(expected_names)

        for log_file, expected_name in zip(split_log_files, expected_names):
            lines = log_file.read_text().split("\n")
            start_lines = [
                line
                for line in lines
                if line.startswith("Gurobi Optimizer version 9.1.2")
            ]
            end_lines = [line for line in lines if line.startswith("Best objective")]

            # Log file has expected name and contains exactly one complete run
            assert log_file.stem == expected_name
            assert len(start_lines) == 1
            assert len(end_lines) == 1


def test_no_logfile_error():
    with pytest.raises(FileNotFoundError):
        glt.parse("/file/with/a/tyop")


@pytest.fixture
def log_tree(tmp_path):
    """A directory tree with logs at three depths, and a file that isn't a log."""
    source = Path("data/1202-TimeLimit300-k16x240-0.log")
    logs = [
        tmp_path / "a.log",
        tmp_path / "sub" / "b.log",
        tmp_path / "sub" / "deep" / "c.log",
    ]
    for log in logs:
        log.parent.mkdir(exist_ok=True)
        shutil.copy(source, log)
    (tmp_path / "sub" / "notes.txt").write_text("not a log")
    return tmp_path


def parsed_files(patterns):
    """Parse, and return the names of the parsed files."""
    logfiles = glt.parse(patterns).summary()["LogFilePath"]
    assert logfiles.apply(lambda path: isinstance(path, str)).all()
    return [Path(path).name for path in logfiles]


def test_parse_path(log_tree):
    assert parsed_files(log_tree / "a.log") == ["a.log"]
    assert parsed_files([log_tree / "a.log", str(log_tree / "sub" / "b.log")]) == [
        "a.log",
        "b.log",
    ]


def test_parse_path_with_pattern(log_tree):
    assert parsed_files(log_tree / "*.log") == ["a.log"]


@pytest.mark.parametrize("pathtype", [str, Path])
def test_parse_directory(log_tree, pathtype):
    """Only .log files directly inside the directory are read."""
    assert parsed_files(pathtype(log_tree)) == ["a.log"]
    assert parsed_files(pathtype(log_tree / "sub")) == ["b.log"]


def test_parse_recursive_pattern(log_tree):
    assert parsed_files(f"{log_tree}/**/*.log") == ["a.log", "b.log", "c.log"]
    assert parsed_files(f"{log_tree}/**/c.log") == ["c.log"]


def test_parse_pattern_matching_directory(log_tree):
    """Directories matched by a pattern are skipped."""
    assert parsed_files(f"{log_tree}/*") == ["a.log"]


def test_parse_overlapping_inputs(log_tree):
    """Each file is only parsed once."""
    assert parsed_files([log_tree, log_tree / "a.log", f"{log_tree}/**/*.log"]) == [
        "a.log",
        "b.log",
        "c.log",
    ]


def test_parse_special_characters(log_tree):
    """Existing paths are used as they are, even if they look like patterns."""
    directory = log_tree / "run[1]"
    directory.mkdir()
    shutil.copy(log_tree / "a.log", directory / "d[2].log")
    assert parsed_files(directory) == ["d[2].log"]
    assert parsed_files(directory / "d[2].log") == ["d[2].log"]


def test_parse_directory_without_logs(log_tree):
    """Logs in subdirectories don't count."""
    (log_tree / "a.log").unlink()
    with pytest.raises(FileNotFoundError):
        glt.parse(log_tree)


def test_get_dataframe_path(log_tree):
    assert len(glt.get_dataframe(log_tree)) == 1


def test_changed_params_v2():
    logpaths = [
        "tests/assets/lp_barrier.log",
        "tests/assets/lp_concurrent.log",
        "tests/assets/lp_simplex.log",
        "tests/assets/mip.log",
        "tests/assets/mip_norel.log",
        "tests/assets/multiknapsack.log",
        "tests/assets/nonconvex.log",
        "tests/assets/qp.log",
    ]

    summary = glt.parse(logpaths, warnings_action="ignore").summary()

    modeltype = summary.set_index("LogFilePath")["ChangedParams"][logpaths].values
    expected = [
        {"TimeLimit": 300, "Method": 2, "CrossoverBasis": 1},
        {"TimeLimit": 300, "Method": 3},
        {"TimeLimit": 300, "Method": 0},
        {"TimeLimit": 900, "Method": 2},
        {"NoRelHeurWork": 60},
        {},
        {"TimeLimit": 900, "NonConvex": 2},
        {},
    ]
    np.testing.assert_array_equal(modeltype, expected)


def test_model_type():
    logpaths = [
        "tests/assets/lp_barrier.log",
        "tests/assets/lp_concurrent.log",
        "tests/assets/lp_simplex.log",
        "tests/assets/mip.log",
        "tests/assets/mip_norel.log",
        "tests/assets/multiknapsack.log",
        "tests/assets/nonconvex.log",
        "tests/assets/qp.log",
    ]

    summary = glt.parse(logpaths, warnings_action="ignore").summary()

    modeltype = summary.set_index("LogFilePath")["ModelType"][logpaths].values
    np.testing.assert_array_equal(
        modeltype, ["LP", "LP", "LP", "MIP", "MIP", "MIP", "QCP", "QCP"]
    )


def test_raise_warning():
    logpath = ("tests/assets/multiknapsack.log",)
    with pytest.raises(RuntimeError):
        glt.parse(logpath, warnings_action="raise")


def test_warn_warning():
    logpath = ("tests/assets/multiknapsack.log",)
    with pytest.warns(RuntimeWarning):
        glt.parse(logpath, warnings_action="warn")


def test_unknown_parameter_warning():
    logpath = ("tests/assets/gurobipy/empty.log",)
    with pytest.raises(RuntimeError):
        glt.parse(logpath, warnings_action="raise")


# A log with no "Read MPS format model from file" line, as written for models built
# in gurobipy, Compute Server jobs and tuning workers.
NO_MODEL_FILE_LOG = """\
Gurobi Optimizer version 12.0.1 build v12.0.1rc0 (mac64[arm] - Darwin 24.5.0 24F74)
{name_line}
Optimize a model with 0 rows, 0 columns and 0 nonzeros
Presolve time: 0.00s
Presolve: All rows and columns removed
Iteration    Objective       Primal Inf.    Dual Inf.      Time
       0    0.0000000e+00   0.000000e+00   0.000000e+00      0s

Solved in 0 iterations and 0.00 seconds (0.00 work units)
Optimal objective  0.000000000e+00
"""


def _write_log(path, *model_names):
    """Write a log with one run per model name. None gives a run with no name."""
    path.write_text(
        "".join(
            NO_MODEL_FILE_LOG.format(name_line=f"Solving model {name}" if name else "")
            for name in model_names
        )
    )
    return path


@pytest.mark.parametrize(
    "model_name, expected",
    [
        ("glass4", "glass4"),
        ("glass4.mps", "glass4"),
        ("glass4.mps.bz2", "glass4"),
        ("glass4.LP.gz", "glass4"),
        ("plan v1.2", "plan v1.2"),  # not a file extension
        ("2024", "2024"),  # parsed as an integer
        (".mps", ".mps"),  # nothing left without the extension
    ],
)
def test_model_from_model_name(tmp_path, model_name, expected):
    log = _write_log(tmp_path / "some-log.log", model_name)
    summary = glt.parse(log).summary()
    assert summary["Model"].tolist() == [expected]
    assert summary["Log"].tolist() == ["some-log"]
    # There was no model file, so these are not made up.
    assert "ModelFile" not in summary
    assert "ModelFilePath" not in summary


def test_log_from_model_name_strips_model_and_seed(tmp_path):
    log = _write_log(tmp_path / "912-Cuts0-glass4-0.log", "glass4.mps")
    assert glt.parse(log).summary()["Log"].tolist() == ["912-Cuts0"]


def test_log_without_model_name(tmp_path):
    log = _write_log(tmp_path / "some-log.log", None)
    summary = glt.parse(log).summary()
    assert summary["Log"].tolist() == ["some-log"]
    assert "Model" not in summary


def test_log_numbered_without_model_file(tmp_path):
    log = _write_log(tmp_path / "tune.log", "glass4", "glass4", None)
    summary = glt.parse(log).summary()
    assert summary["LogNumber"].tolist() == [1, 2, 3]
    assert summary["Log"].tolist() == ["tune-1", "tune-2", "tune-3"]
    assert summary["Model"].tolist()[:2] == ["glass4", "glass4"]
    assert pd.isna(summary["Model"].iloc[2])


def test_log_filled_when_only_some_have_model_file():
    paths = ["tests/assets/mip.log", "tests/assets/gurobipy/read.log"]
    summary = glt.parse(paths, warnings_action="ignore").summary()
    summary = summary.set_index("LogFilePath")
    assert summary["Log"][paths].tolist() == ["mip", "read"]
    assert summary["Model"][paths[0]] == "momentum3"
    assert pd.isna(summary["Model"][paths[1]])


def test_progress_has_log_without_model_file():
    path = "tests/assets/multiobjective/1201-mobj1.log"
    progress = glt.parse(path).progress("nodelog")
    assert progress["Log"].eq("1201-mobj1").all()


def test_model_file_log_not_numbered():
    """Runs that name their model file keep the same label, whatever their number."""
    summary = glt.parse("tests/assets/combined/glass4-logs1.log").summary()
    assert summary["Log"].eq("glass4-logs1").all()
    assert summary["Model"].eq("glass4").all()


@pytest.fixture(params=["INFO starting service\nINFO done\n", ""])
def unrelated_log(tmp_path, request):
    """A .log file with no Gurobi log in it."""
    path = tmp_path / "unrelated.log"
    path.write_text(request.param)
    return path


def test_unrelated_log_skipped(unrelated_log):
    logfile = "tests/assets/mip.log"
    with pytest.warns(RuntimeWarning, match="no Gurobi log found") as record:
        result = glt.parse([unrelated_log, logfile])
    assert [str(w.message) for w in record] == [
        f"{unrelated_log}: no Gurobi log found, file skipped"
    ]
    assert_frame_equal(result.summary(), glt.parse(logfile).summary())


def test_unrelated_log_ignore(unrelated_log):
    """The file is still skipped when warnings are ignored."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        result = glt.parse(
            [unrelated_log, "tests/assets/mip.log"], warnings_action="ignore"
        )
    assert result.summary()["LogFilePath"].tolist() == ["tests/assets/mip.log"]


def test_unrelated_log_raise(unrelated_log):
    with pytest.raises(RuntimeError, match="no Gurobi log found") as excinfo:
        glt.parse(unrelated_log, warnings_action="raise")
    assert str(unrelated_log) in str(excinfo.value)


def test_only_unrelated_logs(unrelated_log):
    """Nothing to parse gives empty results, not an error."""
    with pytest.warns(RuntimeWarning, match="no Gurobi log found"):
        result = glt.parse(unrelated_log)
    assert result.summary().empty
    assert result.summary(prettyparams=True).empty
    assert result.progress("nodelog").empty
    assert result.common_log_data().empty
    assert result.multiobj_summary().empty


def test_unrelated_log_not_rewritten(unrelated_log, tmp_path):
    outdir = tmp_path / "rewritten"
    glt.parse(unrelated_log, write_to_dir=outdir, warnings_action="ignore")
    assert list(outdir.iterdir()) == []


def test_text_before_header_not_skipped(tmp_path):
    """Output from a script before the solve does not hide the Gurobi log."""
    log = tmp_path / "script.log"
    log.write_text("INFO building\n" + Path("tests/assets/mip.log").read_text())
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert len(glt.parse(log).summary()) == 1
