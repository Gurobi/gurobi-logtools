import re
from typing import Any, Dict

from gurobi_logtools.parsers.util import (
    ParseResult,
    Parser,
    convert_data_types,
    float_pattern,
    typeconvert_groupdict,
)


class NodeLogParser(Parser):
    tree_search_start = re.compile(r" Expl Unexpl(.*)It/Node Time$")

    tree_search_final_stats = [
        re.compile(
            rf"Explored (?P<NodeCount>\d+) nodes \((?P<IterCount>\d+) simplex iterations\) in (?P<Runtime>{float_pattern}) seconds \((?P<Work>{float_pattern}) work units\)",
        ),
        re.compile(
            r"Explored (?P<NodeCount>\d+) nodes \((?P<IterCount>\d+) simplex iterations\) in (?P<Runtime>[^\s]+) seconds",
        ),
        re.compile(
            r"Best objective (?P<ObjVal>[^,]+), best bound (?P<ObjBound>[^,]+), gap (?P<MIPGap>.*)$",
        ),
    ]

    line_types = [
        # tree_search_full_log_line_regex
        re.compile(
            rf"\s\s*(?P<CurrentNode>\d+)\s+(?P<RemainingNodes>\d+)\s+(?P<Obj>{float_pattern})\s+(?P<Depth>\d+)\s+(?P<IntInf>\d+)\s+(?P<Incumbent>({float_pattern}|-))\s+(?P<BestBd>{float_pattern})\s+(?P<Gap>(-|{float_pattern}%))\s+(?P<ItPerNode>({float_pattern}|-))\s+(?P<Time>\d+)s",
        ),
        # tree_search_nodepruned_line_regex
        re.compile(
            rf"\s\s*(?P<CurrentNode>\d+)\s+(?P<RemainingNodes>\d+)\s+(?P<Pruned>(cutoff|infeasible|postponed))\s+(?P<Depth>\d+)\s+(?P<Incumbent>(-|{float_pattern}))\s+(?P<BestBd>{float_pattern})\s+(?P<Gap>(-|{float_pattern}%))\s+(?P<ItPerNode>({float_pattern}|-))\s+(?P<Time>\d+)s",
        ),
        # tree_search_new_solution_heuristic_log_line_regex
        re.compile(
            rf"(?P<NewSolution>H)\s*(?P<CurrentNode>\d+)\s+(?P<RemainingNodes>\d+)\s+(?P<Incumbent>({float_pattern}|-))\s+(?P<BestBd>{float_pattern})\s+(?P<Gap>{float_pattern}%)\s+(?P<ItPerNode>(-|{float_pattern}))\s+(?P<Time>\d+)s",
        ),
        # tree_search_new_solution_branching_log_line_regex
        re.compile(
            rf"(?P<NewSolution>\*)\s*(?P<CurrentNode>\d+)\s+(?P<RemainingNodes>\d+)\s+(?P<Depth>\d+)\s+(?P<Incumbent>({float_pattern}|-))\s+(?P<BestBd>{float_pattern})\s+(?P<Gap>{float_pattern}%)\s+(?P<ItPerNode>({float_pattern}|-))\s+(?P<Time>\d+)s",
        ),
        # tree_search_submip_activity_line_regex
        re.compile(
            rf"\s\s*(?P<CurrentNode>\d+)\s+(?P<RemainingNodes>\d+)\s+(?P<Incumbent>({float_pattern}|-))\s+(?P<BestBd>{float_pattern})\s+(?P<Gap>(-|{float_pattern}%))\s+(?P<ItPerNode>({float_pattern}|-))\s+(?P<Time>\d+)s",
        ),
    ]
    cut_report_start = re.compile(r"Cutting planes:")
    cut_report_line = re.compile(r"  (?P<Name>[\w\- ]+): (?P<Count>\d+)")

    def __init__(self):
        """Initialize the NodeLog parser."""
        self._summary: Dict[str, Any] = {}
        self._cuts = {}
        self._progress = []
        self._in_cut_report = False
        self._started = False

    def get_summary(self) -> Dict:
        """Return the current parsed summary."""
        summary = self._summary
        summary.update({f"Cuts: {name}": count for name, count in self._cuts.items()})
        return summary

    def parse(self, line: str) -> ParseResult:
        """Parse the given log line to populate summary and progress data.

        Args:
            line (str): A line in the log file.

        Returns:
           Dict[str, Any]: A dictionary containing the parsed data. Empty if the line does not
            match any pattern.

        """
        for regex in self.tree_search_final_stats:
            match = regex.match(line)
            if match:
                parse_result = typeconvert_groupdict(match)
                self._summary.update(parse_result)
                return ParseResult(parse_result)

        match = self.cut_report_start.match(line)
        if match:
            self._in_cut_report = True
            return ParseResult({"Init": "cutreport"})

        if self._in_cut_report:
            match = self.cut_report_line.match(line)
            if match:
                self._cuts[match.group("Name")] = convert_data_types(
                    match.group("Count"),
                )
                return ParseResult(self._cuts)

        # Wait for the header before matching any log lines.
        if not self._started:
            match = self.tree_search_start.match(line)
            if match:
                self._started = True
                return ParseResult({"Init": "treesearch"})
            return ParseResult(matched=False)

        # Match log lines.
        for regex in self.line_types:
            match = regex.match(line)
            if match:
                parse_result = typeconvert_groupdict(match)
                if parse_result:
                    self._progress.append(parse_result)
                return ParseResult(parse_result)

        return ParseResult(matched=False)

    def get_progress(self) -> list:
        """Return the progress of the search tree."""
        result = list(self._progress)
        if "Runtime" in self._summary:
            # Final statistics are added as a final tracked line.
            result.append(
                {
                    "Incumbent": self._summary.get("ObjVal"),
                    "BestBd": self._summary.get("ObjBound"),
                    "Gap": self._summary.get("MIPGap"),
                    "CurrentNode": self._summary.get("NodeCount"),
                    "Time": self._summary.get("Runtime"),
                },
            )
        return result
