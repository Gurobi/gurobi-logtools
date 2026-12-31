import re
from typing import Any, Dict, Union

from gurobi_logtools.parsers.barrier import BarrierParser
from gurobi_logtools.parsers.crossover import CrossoverParser
from gurobi_logtools.parsers.nlbarrier import NonLinearBarrierParser
from gurobi_logtools.parsers.pdhg import PdhgParser
from gurobi_logtools.parsers.pretree_solutions import PreTreeSolutionParser
from gurobi_logtools.parsers.simplex import SimplexParser
from gurobi_logtools.parsers.util import ParseResult, Parser, typeconvert_groupdict


class OrderingParser(Parser):
    ordering_pattern = re.compile(r"Ordering time: (?P<OrderingTime>[\d\.]+)s")

    def __init__(self):
        self._summary: Dict[str, Any] = {}

    def parse(self, line) -> ParseResult:
        match = OrderingParser.ordering_pattern.match(line)
        if match:
            parse_result = typeconvert_groupdict(match)
            self._summary.update(parse_result)
            return ParseResult(parse_result)

        return ParseResult(matched=False)

    def get_summary(self) -> Dict:
        """Return the current parsed summary."""
        summary = self._summary.copy()
        return summary


class ContinuousParser(Parser):
    _NonLinearBarrierParser = NonLinearBarrierParser
    # The pattern indicating the start or the termination of the barrier/simplex
    # in case of solving a MIP. In some cases, the log might only include this one
    # line
    mip_relaxation_pattern = re.compile(
        r"Root relaxation: objective (?P<RelaxObj>[^,]+), (?P<RelaxIterCount>\d+) iterations, (?P<RelaxTime>[^\s]+) seconds",
    )

    barrier_interruption_pattern = re.compile(
        r"Barrier solve interrupted - model solved by another algorithm",
    )

    continuous_termination_patterns = [
        re.compile(
            r"(?P<SUBOPTIMAL>Sub-optimal termination)(?: - objective (?P<ObjVal>.*))$",
        ),
        re.compile(r"(?P<OPTIMAL>(Optimal|Solution) objective\s+(?P<ObjVal>.*))$"),
    ]

    def __init__(self, pretree_solution_parser: PreTreeSolutionParser):
        """Initialize the Continuous parser."""
        self._ordering_parser = OrderingParser()
        self._barrier_parser = BarrierParser()
        self._nonlinear_barrier_parser = self._NonLinearBarrierParser()
        self._pdhg_parser = PdhgParser()
        self._simplex_parser = SimplexParser()
        self._crossover_parser = CrossoverParser()

        self._summary: Dict[str, Any] = {}

        self._current_pattern: Union[str, None] = None
        self._next_phase_started = False

        self._pretree_solution_parser = pretree_solution_parser

    def parse(self, line: str) -> ParseResult:
        """Parse the given log line to populate summary and progress data.

        It defers to the simplex and the barrier parsers as needed.

        Args:
            line (str): A line in the log file.

        Returns:
           Dict[str, Any]: A dictionary containing the parsed data. Empty if the line does not
            match any pattern.

        """
        if parse_result := self._pretree_solution_parser.parse(line):
            return parse_result

        if parse_result := self._ordering_parser.parse(line):
            return parse_result

        mip_relaxation_match = ContinuousParser.mip_relaxation_pattern.match(line)
        if mip_relaxation_match:
            self._current_pattern = "relaxation"
            parse_result = typeconvert_groupdict(mip_relaxation_match)
            self._summary.update(parse_result)
            return ParseResult(parse_result)

        for pattern in ContinuousParser.continuous_termination_patterns:
            match = pattern.match(line)
            if match:
                parse_result = typeconvert_groupdict(match)
                for key, value in parse_result.items():
                    if key in ["OPTIMAL", "SUBOPTIMAL"]:
                        self._summary.update({"Status": key})
                    else:
                        self._summary.update({key: value})
                return ParseResult(parse_result)

        if self._current_pattern is None:
            if parse_result := self._barrier_parser.parse(line):
                self._current_pattern = "barrier"
                return parse_result
            if parse_result := self._nonlinear_barrier_parser.parse(line):
                self._current_pattern = "nlbarrier"
                return parse_result
            if parse_result := self._pdhg_parser.parse(line):
                self._current_pattern = "pdhg"
                return parse_result
            if parse_result := self._simplex_parser.parse(line):
                self._current_pattern = "simplex"
                return parse_result

            return ParseResult(matched=False)

        if self._current_pattern == "barrier":
            parse_result = self._barrier_parser.parse(line)
            if parse_result:
                return parse_result

            # If the barrier gets interrupted during the concurrent or there are
            # extra simplex iterations, switch to simplex
            if ContinuousParser.barrier_interruption_pattern.match(
                line
            ) or self._simplex_parser.parse(line):
                self._start_next_phase("simplex")
                return ParseResult({"Init": "simplex"})
            if self._crossover_parser.parse(line):
                self._start_next_phase("crossover")

        if self._current_pattern == "nlbarrier":
            parse_result = self._nonlinear_barrier_parser.parse(line)
            if parse_result:
                return parse_result
            if self._crossover_parser.parse(line):
                self._start_next_phase("crossover")

        if self._current_pattern == "pdhg":
            parse_result = self._pdhg_parser.parse(line)
            # For now PDHG does not run concurrently with other methods so
            # no interruptions have to be dealt with
            if parse_result:
                return parse_result
            if self._crossover_parser.parse(line):
                self._start_next_phase("crossover")

        if self._current_pattern == "crossover":
            parse_result = self._crossover_parser.parse(line)
            if parse_result:
                return parse_result

            # If the crossover gets interrupted during the concurrent or there are
            # extra simplex iterations, switch to simplex
            if ContinuousParser.barrier_interruption_pattern.match(
                line
            ) or self._simplex_parser.parse(line):
                self._current_pattern = "simplex"
                return ParseResult({"Init": "simplex"})

        if self._current_pattern == "simplex":
            parse_result = self._simplex_parser.parse(line)
            return parse_result

        return ParseResult(matched=False)

    def _start_next_phase(self, pattern: str) -> None:
        """Switch from barrier or PDHG to crossover or simplex.

        The barrier or PDHG status is then no longer final. The status is printed
        again at the end of the solve.
        """
        self._current_pattern = pattern
        self._next_phase_started = True
        self._summary.pop("Status", None)

    def get_summary(self) -> Dict:
        """Return the current parsed summary."""
        self._summary.update(self._ordering_parser.get_summary())
        self._summary.update(self._barrier_parser.get_summary())
        self._summary.update(self._nonlinear_barrier_parser.get_summary())
        self._summary.update(self._pdhg_parser.get_summary())
        self._summary.update(self._crossover_parser.get_summary())
        self._summary.update(self._simplex_parser.get_summary())
        if (
            self._next_phase_started
            and "Runtime" not in self._simplex_parser.get_summary()
        ):
            # The log stops before the end of the solve, so the only runtime
            # available is the one of barrier or PDHG.
            self._summary.pop("Runtime", None)
        return self._summary

    def get_progress(self) -> list:
        """Return the detailed progress in the continuous method."""
        return [
            *self._barrier_parser.get_progress(),
            *self._nonlinear_barrier_parser.get_progress(),
            *self._pdhg_parser.get_progress(),
            *self._crossover_parser.get_progress(),
            *self._simplex_parser.get_progress(),
        ]
