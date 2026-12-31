from datetime import datetime

import pytest

from gurobi_logtools.parsers.single_log import SingleLogParser
from gurobi_logtools.parsers.util import parse_lines


def test_mip_norel_log():
    parser = SingleLogParser()
    with open("tests/assets/mip_norel.log") as infile:
        parse_lines(parser, infile)
    # Check that something is populated for all parsers.
    assert parser.header_parser.get_summary()
    assert parser.presolve_parser.get_summary()
    assert parser.norel_parser.get_summary()
    assert parser.norel_parser.get_progress()
    assert parser.continuous_parser.get_summary()
    assert parser.continuous_parser.get_progress()
    assert parser.nodelog_parser.get_summary()
    assert parser.nodelog_parser.get_progress()
    assert parser.termination_parser.get_summary()
    # Combined summary data.
    summary = parser.get_summary()
    assert summary["Version"] == "9.1.2"
    assert summary["Platform"] == "mac64, gurobi_cl"
    assert summary["NumVars"] == 322
    assert summary["PresolvedNumIntVars"] == 297
    assert summary["NoRelBestSol"] == 1.200013e09
    assert summary["NodeCount"] == 5135
    assert summary["Status"] == "OPTIMAL"
    assert summary["ObjVal"] == 1.2000126e09
    assert summary["Runtime"] == 93.70
    assert summary["ModelType"] == "MIP"
    assert summary["BoundVio"] == 2e-05
    assert summary["ConstrVio"] == 1.02140518e-14
    assert summary["IntVio"] == 3e-05

    norel_progress = parser.norel_parser.get_progress()
    assert len(norel_progress) == 15
    rootlp_progress = parser.continuous_parser.get_progress()
    assert len(rootlp_progress) == 2
    nodelog_progress = parser.nodelog_parser.get_progress()
    assert len(nodelog_progress) == 7


def test_incomplete_mip_does_not_report_root_relaxation_as_optimal():
    parser = SingleLogParser()
    incomplete = False
    with open("tests/assets/mip.log") as infile:
        for line in infile:
            if line.startswith("    Nodes"):
                incomplete = True
                break
            parser.parse(line)

    assert incomplete
    summary = parser.get_summary()
    assert summary["ModelType"] == "MIP"
    assert summary["RelaxObj"] == 9.352922e04
    assert "Status" not in summary
    assert "Runtime" not in summary


def test_incomplete_continuous_model_solved_as_mip_has_no_final_status():
    parser = SingleLogParser()
    parse_lines(
        parser,
        [
            "Gurobi Optimizer version 13.0.0 build v13.0.0rc1",
            "Optimize a model with 1 rows, 3 columns and 3 nonzeros",
            "Model has 2 quadratic constraints",
            "Continuous model is non-convex -- solving as a MIP",
            "Solved in 5 iterations and 0.10 seconds (0.01 work units)",
            "Optimal objective 1.00000000e+00",
        ],
    )

    summary = parser.get_summary()
    assert summary["ModelType"] == "QCP"
    assert "Status" not in summary
    assert "Runtime" not in summary


def _lp_barrier_lines_until(start):
    """Return the lines of lp_barrier.log before the first one with this start."""
    with open("tests/assets/lp_barrier.log") as infile:
        lines = infile.read().splitlines()
    return lines[: next(i for i, line in enumerate(lines) if line.startswith(start))]


@pytest.mark.parametrize(
    "cut_before",
    [
        "   57249 DPushes",  # just after the crossover log starts
        "  Push phase complete",
        "Extra simplex iterations",
        "Solved in",
    ],
)
def test_incomplete_crossover_has_no_final_status(cut_before):
    """The barrier result is not final if crossover has started."""
    parser = SingleLogParser()
    parse_lines(parser, _lp_barrier_lines_until(cut_before))
    for _ in range(2):  # repeated calls give the same result
        summary = parser.get_summary()
        assert "Status" not in summary
        assert "Runtime" not in summary
        assert summary["BarrierRuntime"] == 4.83
        assert summary["BarIterCount"] == 17


def test_barrier_without_crossover_is_final():
    parser = SingleLogParser()
    parse_lines(parser, _lp_barrier_lines_until("Crossover log"))
    summary = parser.get_summary()
    assert summary["Status"] == "OPTIMAL"
    assert summary["Runtime"] == 4.83


def test_crossover_stopped_by_time_limit():
    parser = SingleLogParser()
    parse_lines(
        parser,
        [
            *_lp_barrier_lines_until("  Push phase complete"),
            "Stopped in 1234 iterations and 9.00 seconds (12.00 work units)",
            "Time limit reached",
        ],
    )
    summary = parser.get_summary()
    assert summary["Status"] == "TIME_LIMIT"
    assert summary["Runtime"] == 9.0


BARRIER_LINES = [
    "Iter       Primal          Dual         Primal    Dual     Compl     Time",
    "Barrier solved model in 17 iterations and 4.83 seconds (6.45 work units)",
]
PDHG_LINES = [
    "Start PDHG using 1 threads",
    "PDHG solved model in 17 iterations and 4.83 seconds (6.45 work units)",
]


@pytest.mark.parametrize(
    "first_phase, next_phase",
    [
        (BARRIER_LINES, "Crossover log..."),
        (BARRIER_LINES, "Crossover time: 1.23 seconds (1.78 work units)"),
        (
            BARRIER_LINES,
            "Iteration    Objective       Primal Inf.    Dual Inf.      Time",
        ),
        (PDHG_LINES, "Crossover log..."),
        (PDHG_LINES, "Crossover time: 1.23 seconds (1.78 work units)"),
    ],
)
def test_result_before_next_phase_is_not_final(first_phase, next_phase):
    solved = [
        "Gurobi Optimizer version 13.0.0 build v13.0.0rc1",
        "Optimize a model with 1 rows, 3 columns and 3 nonzeros",
        *first_phase,
        "Optimal objective 1.00000000e+00",
    ]

    parser = SingleLogParser()
    parse_lines(parser, solved)
    assert parser.get_summary()["Status"] == "OPTIMAL"
    assert parser.get_summary()["Runtime"] == 4.83

    parser = SingleLogParser()
    parse_lines(parser, [*solved, next_phase])
    assert "Status" not in parser.get_summary()
    assert "Runtime" not in parser.get_summary()

    parse_lines(
        parser,
        [
            "Solved in 5 iterations and 9.18 seconds (13.22 work units)",
            "Optimal objective 2.00000000e+00",
        ],
    )
    assert parser.get_summary()["Status"] == "OPTIMAL"
    assert parser.get_summary()["Runtime"] == 9.18


def test_lp_barrier():
    parser = SingleLogParser()
    with open("tests/assets/lp_barrier.log") as infile:
        parse_lines(parser, infile)
    # Test relevant bits are populated.
    assert parser.header_parser.get_summary()
    assert parser.presolve_parser.get_summary()
    assert parser.continuous_parser.get_summary()
    assert not parser.norel_parser.get_summary()
    assert not parser.nodelog_parser.get_summary()
    # Combined summary data.
    summary = parser.get_summary()
    assert summary["Version"] == "9.5.0"
    assert summary["ModelName"] == "savsched1.mps"
    assert summary["OrderingTime"] == 0.41
    assert summary["BarIterCount"] == 17
    assert summary["Runtime"] == 9.18
    assert summary["Status"] == "OPTIMAL"
    assert summary["ModelType"] == "LP"
    assert summary["BoundVio"] == 1e-05
    assert summary["ConstrVio"] == 2e-05
    assert summary["DualVio"] == 3e-05
    assert summary["ComplVio"] == 4e-05

    rootlp_progress = parser.continuous_parser.get_progress()
    assert len(rootlp_progress) == 23


def test_lp_simplex():
    parser = SingleLogParser()
    with open("tests/assets/lp_simplex.log") as infile:
        parse_lines(parser, infile)
    # Test relevant bits are populated.
    assert parser.header_parser.get_summary()
    assert parser.presolve_parser.get_summary()
    assert parser.continuous_parser.get_summary()
    assert not parser.norel_parser.get_summary()
    assert not parser.nodelog_parser.get_summary()
    assert parser.termination_parser.get_summary()
    # Combined summary data.
    summary = parser.get_summary()
    assert summary["Version"] == "9.5.0"
    assert summary["IterCount"] == 75321
    assert summary["Runtime"] == 300.00
    assert summary["Status"] == "TIME_LIMIT"
    assert summary["ModelType"] == "LP"

    rootlp_progress = parser.continuous_parser.get_progress()
    assert len(rootlp_progress) == 60


def test_multiknapsack():
    parser = SingleLogParser()
    with open("tests/assets/multiknapsack.log") as infile:
        parse_lines(parser, infile)
    # Test relevant bits are populated.
    assert parser.header_parser.get_summary()
    assert parser.presolve_parser.get_summary()
    assert parser.norel_parser.get_summary()
    assert parser.norel_parser.get_progress()
    assert parser.continuous_parser.get_summary()
    assert not parser.continuous_parser.get_progress()
    assert parser.pretree_solution_parser.get_summary()
    assert parser.pretree_solution_parser.get_progress()
    assert parser.nodelog_parser.get_summary()
    assert parser.nodelog_parser.get_progress()
    assert parser.termination_parser.get_summary()
    # Combined summary data.
    summary = parser.get_summary()
    assert summary["Version"] == "9.5.0"
    assert summary["IterCount"] == 2566
    assert summary["Runtime"] == 1.27
    assert summary["Status"] == "OPTIMAL"
    assert summary["ModelType"] == "MIP"

    pretreesols_progress = parser.pretree_solution_parser.get_progress()
    assert len(pretreesols_progress) == 2


def test_multiknapsack_iter():
    parser = SingleLogParser()

    parsed_lines = [
        None,
        {
            "Platform": "mac64[x86], gurobi_cl",
            "Time": datetime(2024, 7, 5, 19, 18, 47),
            "Version": "9.5.0",
        },
        None,
        {"LogFile": '"multiknapsack.log"'},
        None,
        None,
        {"Version": "9.5.0"},
        None,
        None,
        {"ModelFilePath": "multiknapsack.mps.bz2"},
        {"ReadingTime": 2.31},
        {"Columns": 1000, "ModelName": "", "Nonzeros": 1000000, "Rows": 1000},
        None,
        None,
        None,
        None,
        {"LogicalProcessors": 8, "PhysicalCores": 4, "Threads": 8},
        None,
        {"NumConstrs": 1000, "NumNZs": 1000000, "NumVars": 1000},
        {"Fingerprint": "0x1dcb478a"},
        {
            "NumBinVars": 0,
            "NumConVars": 0,
            "NumIntVars": 1000,
        },
        None,
        {"MaxCoeff": 1.0, "MinCoeff": 8e-07},
        {"MaxObjCoeff": 1.0, "MinObjCoeff": 0.0003},
        {"MaxBound": 0.0, "MinBound": 0.0},
        {"MaxRHS": 10000.0, "MinRHS": 2.0},
        {"Incumbent": 2.650807},
        None,
        {"PresolveTime": 0.63},
        {
            "PresolvedNumConstrs": 249,
            "PresolvedNumNZs": 249000,
            "PresolvedNumVars": 1000,
        },
        {
            "PresolvedNumBinVars": 0,
            "PresolvedNumConVars": 0,
            "PresolvedNumIntVars": 1000,
        },
        None,
        {"Init": "norel"},
        {"Incumbent": 15.6561779},
        {"Incumbent": 20.2661725},
        {"Incumbent": 21.6309598},
        {"Incumbent": 23.7055101},
        {"Incumbent": 24.1081356},
        {"BestBd": 24.6734, "Incumbent": 24.1081356, "Time": 8},
        {"BestBd": 24.6734, "Incumbent": 24.1081356, "Time": 15},
        {"BestBd": 24.6734, "Incumbent": 24.1081356, "Time": 21},
        {"BestBd": 24.6734, "Incumbent": 24.1081356, "Time": 29},
        None,
        {"RelaxIterCount": 32, "RelaxObj": 24.67344, "RelaxTime": 0.02},
        None,
        {"Incumbent": 15.5735142},
        None,
        None,
        {"Init": "treesearch"},
        None,
        {
            "BestBd": 24.67344,
            "CurrentNode": 0,
            "Depth": 0,
            "Gap": 0.584,
            "Incumbent": 15.57351,
            "IntInf": 5,
            "ItPerNode": None,
            "Obj": 24.67344,
            "RemainingNodes": 0,
            "Time": 0,
        },
        {
            "BestBd": 24.67344,
            "CurrentNode": 0,
            "Gap": 0.0345,
            "Incumbent": 23.8510977,
            "ItPerNode": None,
            "NewSolution": "H",
            "RemainingNodes": 0,
            "Time": 0,
        },
        {
            "BestBd": 24.67344,
            "CurrentNode": 0,
            "Gap": 0.023399999999999997,
            "Incumbent": 24.1081356,
            "ItPerNode": None,
            "NewSolution": "H",
            "RemainingNodes": 0,
            "Time": 0,
        },
        {
            "BestBd": 24.54405,
            "CurrentNode": 0,
            "Depth": 0,
            "Gap": 0.0181,
            "Incumbent": 24.10814,
            "IntInf": 7,
            "ItPerNode": None,
            "Obj": 24.54405,
            "RemainingNodes": 0,
            "Time": 1,
        },
        {
            "BestBd": 24.54405,
            "CurrentNode": 0,
            "Depth": 0,
            "Gap": 0.0181,
            "Incumbent": 24.10814,
            "IntInf": 5,
            "ItPerNode": None,
            "Obj": 24.54405,
            "RemainingNodes": 0,
            "Time": 1,
        },
        {
            "BestBd": 24.54405,
            "CurrentNode": 0,
            "Depth": 0,
            "Gap": 0.0181,
            "Incumbent": 24.10814,
            "IntInf": 7,
            "ItPerNode": None,
            "Obj": 24.54405,
            "RemainingNodes": 0,
            "Time": 1,
        },
        {
            "BestBd": 24.49025,
            "CurrentNode": 0,
            "Depth": 0,
            "Gap": 0.0159,
            "Incumbent": 24.10814,
            "IntInf": 6,
            "ItPerNode": None,
            "Obj": 24.49025,
            "RemainingNodes": 0,
            "Time": 1,
        },
        {
            "BestBd": 24.48961,
            "CurrentNode": 0,
            "Depth": 0,
            "Gap": 0.0158,
            "Incumbent": 24.10814,
            "IntInf": 7,
            "ItPerNode": None,
            "Obj": 24.48961,
            "RemainingNodes": 0,
            "Time": 1,
        },
        {
            "BestBd": 24.45227,
            "CurrentNode": 0,
            "Depth": 0,
            "Gap": 0.0143,
            "Incumbent": 24.10814,
            "IntInf": 8,
            "ItPerNode": None,
            "Obj": 24.45227,
            "RemainingNodes": 0,
            "Time": 1,
        },
        {
            "BestBd": 24.40551,
            "CurrentNode": 0,
            "Depth": 0,
            "Gap": 0.0123,
            "Incumbent": 24.10814,
            "IntInf": 8,
            "ItPerNode": None,
            "Obj": 24.40551,
            "RemainingNodes": 0,
            "Time": 1,
        },
        {
            "BestBd": 24.40551,
            "CurrentNode": 0,
            "Depth": 0,
            "Gap": 0.0123,
            "Incumbent": 24.10814,
            "IntInf": 8,
            "ItPerNode": None,
            "Obj": 24.40551,
            "RemainingNodes": 2,
            "Time": 1,
        },
        None,
        {"Init": "cutreport"},
        {"Gomory": 8},
        {"Gomory": 8, "Lift-and-project": 1},
        None,
        {"IterCount": 2566, "NodeCount": 838, "Runtime": 1.27, "Work": 0.53},
        {"Cores": 8, "Threads": 8},
        None,
        {"Cores": 8, "SolCount": 5, "Threads": 8},
        None,
        {"Cores": 8, "SolCount": 5, "Status": "OPTIMAL", "Threads": 8},
        {"MIPGap": 0.0, "ObjBound": 24.10813557868, "ObjVal": 24.10813557868},
    ]

    with open("tests/assets/multiknapsack.log") as infile:
        lines = iter(infile)
        res = [parser.parse(line).result for line in lines]
        assert res == parsed_lines
