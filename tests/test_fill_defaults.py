import warnings

import pandas as pd
import pytest
from pandas.api.types import is_float_dtype, is_integer_dtype
from pandas.testing import assert_frame_equal

import gurobi_logtools as glt
from gurobi_logtools.helpers import (
    fill_default_parameters,
    fill_default_parameters_nosuffix,
)
from gurobi_logtools.parameters import load_defaults


@pytest.fixture
def clear_defaults_cache():
    """Make sure that warnings are raised, even if a version was used before."""
    load_defaults.cache_clear()
    yield
    load_defaults.cache_clear()


def test_parameter_values():
    summary = glt.get_dataframe(["data/*.log"])
    mipfocus = summary["MIPFocus (Parameter)"]
    assert not mipfocus.isnull().any()
    assert is_integer_dtype(mipfocus)
    assert set(mipfocus.unique()) == {0, 1, 2, 3}


def test_pretty_parameters():
    summary = glt.get_dataframe(["data/*.log"], prettyparams=True)
    presolve = summary["Presolve (Parameter)"]
    assert isinstance(presolve.dtype, pd.CategoricalDtype)
    assert set(presolve.unique()) == {
        "-1: Automatic",
        "1: Conservative",
        "2: Aggressive",
    }
    assert is_float_dtype(summary["TimeLimit (Parameter)"])


def test_fill_default_parameters():
    """Test that '* (Parameter)' columns are default-filled using the
    appropriate Version.
    """
    summary = pd.DataFrame(
        [
            {"Version": "9.1.2", "CrossoverBasis (Parameter)": 1, "Status": "OPTIMAL"},
            {"Version": "9.1.2", "MIPFocus (Parameter)": 1, "Status": "TIME_LIMIT"},
            {"Version": "9.5.0", "Heuristics (Parameter)": 0, "Status": "OPTIMAL"},
        ],
    )
    filled = fill_default_parameters(summary)
    expected = pd.DataFrame(
        [
            {
                "Version": "9.1.2",
                "CrossoverBasis (Parameter)": 1,
                "MIPFocus (Parameter)": 0,
                "Heuristics (Parameter)": 0.05,
                "Status": "OPTIMAL",
            },
            {
                "Version": "9.1.2",
                "CrossoverBasis (Parameter)": 0,
                "MIPFocus (Parameter)": 1,
                "Heuristics (Parameter)": 0.05,
                "Status": "TIME_LIMIT",
            },
            {
                "Version": "9.5.0",
                "CrossoverBasis (Parameter)": -1,
                "MIPFocus (Parameter)": 0,
                "Heuristics (Parameter)": 0.0,
                "Status": "OPTIMAL",
            },
        ],
    )
    assert_frame_equal(filled.sort_index(axis=1), expected.sort_index(axis=1))


def test_fill_default_parameters_nosuffix():
    """The only columns in this input frame are the"""
    parameters = pd.DataFrame(
        [
            {"Version": "9.1.2", "CrossoverBasis": 1},
            {"Version": "9.1.2", "MIPFocus": 1},
            {"Version": "9.5.0", "Heuristics": 0},
        ],
    )
    filled = fill_default_parameters_nosuffix(parameters)
    expected = pd.DataFrame(
        [
            {
                "Version": "9.1.2",
                "CrossoverBasis": 1,
                "MIPFocus": 0,
                "Heuristics": 0.05,
            },
            {
                "Version": "9.1.2",
                "CrossoverBasis": 0,
                "MIPFocus": 1,
                "Heuristics": 0.05,
            },
            {"Version": "9.5.0", "CrossoverBasis": -1, "MIPFocus": 0, "Heuristics": 0},
        ],
    )
    assert_frame_equal(filled.sort_index(axis=1), expected.sort_index(axis=1))


@pytest.mark.parametrize(
    "version,expected",
    [
        ("9.5.0", "9.5.0"),
        ("9.0.10", "9.0.3"),
        ("13.0.10", "13.0.3"),
        ("14.0.1", "14.0.0"),
        ("14.0.1rc0", "14.0.0"),
    ],
)
def test_load_defaults_same_minor_release(clear_defaults_cache, version, expected):
    """A missing technical release silently uses the closest earlier one."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert load_defaults(version) == load_defaults(expected)


@pytest.mark.parametrize(
    "version,expected",
    [
        ("7.5.2", "8.0.0"),
        ("9.2.2", "9.1.2"),
        ("12.5.0", "12.0.3"),
        ("99.0.0", None),
    ],
)
def test_load_defaults_unknown_minor_release(clear_defaults_cache, version, expected):
    """An unknown minor release uses the closest known one, and warns once."""
    with pytest.warns(RuntimeWarning, match=f"Gurobi {version}") as record:
        defaults = load_defaults(version)
        assert load_defaults(version) == defaults
    assert len(record) == 1
    if expected is None:
        # The latest version, which has at least the parameters of 14.0.0
        assert defaults.keys() >= load_defaults("14.0.0").keys()
    else:
        assert defaults == load_defaults(expected)


def test_fill_default_parameters_version_without_file():
    parameters = pd.DataFrame(
        [
            {"Version": "14.0.1", "NLBarIterLimit": 500, "PDHGGPU": 1, "OACuts": 2},
            {"Version": "14.0.1"},
        ],
    )
    filled = fill_default_parameters_nosuffix(parameters)
    assert filled["NLBarIterLimit"].to_list() == [500, 10000]
    assert filled["PDHGGPU"].to_list() == [1, -1]
    assert filled["OACuts"].to_list() == [2, -1]
