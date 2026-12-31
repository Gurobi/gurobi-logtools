"""Top level API for parsing log files.

Usage example:
    import gurobi_logtools.api as glt
    result = glt.parse("data/*.log")
    result.summary()
    result.progress(section="nodelog")

OR, use
    summary = glt.get_dataframe("data/*.log", timeline=False)
    summary, timeline = glt.get_dataframe("data/*.log", timeline=True)
"""

import functools
import glob
import os
from collections import Counter
from pathlib import Path
from typing import Iterable, List, Tuple, Union

import pandas as pd

from gurobi_logtools.helpers import (
    add_categorical_descriptions,
    fill_default_parameters_nosuffix,
    strip_model_and_seed,
    strip_model_extension,
)
from gurobi_logtools.parsers.single_log import SingleLogParser
from gurobi_logtools.parsers.warnings import Warnings, WarningAction

PathOrPattern = Union[str, "os.PathLike[str]"]


def _find_logfiles(pattern: str) -> List[str]:
    """Return the log files for a file name, a directory, or a glob pattern.

    A directory gives the .log files directly inside it. Subdirectories are not
    searched, and directories matched by a pattern are skipped.
    """
    if os.path.isdir(pattern):
        paths = glob.glob(os.path.join(glob.escape(pattern), "*.log"))
    elif os.path.exists(pattern):
        # An existing file is not a pattern, even if it contains special characters.
        paths = [pattern]
    else:
        paths = glob.glob(pattern, recursive=True)
    return [path for path in paths if not os.path.isdir(path)]


class ParsedData:
    _SingleLogParser = SingleLogParser

    def __init__(self, write_to_dir):
        self.write_to_dir = write_to_dir
        self.parsers: List[Tuple[str, int, SingleLogParser]] = []
        self._common = None

    def progress(self, section="nodelog") -> pd.DataFrame:
        """Return the search progress for the given section in the log.

        Args:
            section (str): Possible values are norel, rootlp, and nodelog. Defaults
                to nodelog.

        Returns:
            pd.DataFrame: A data frame representing the progress of the given section
                in the log.

        """
        progress = []
        for logfile, lognumber, parser in self.parsers:
            log = parser.get_progress(section)
            if log:
                progress.append(
                    pd.DataFrame(log).assign(LogFilePath=logfile, LogNumber=lognumber),
                )
        if not progress:
            return pd.DataFrame()

        return pd.merge(
            left=pd.concat([df.dropna(axis=1, how="all") for df in progress]),
            right=self.common_log_data(),
            how="left",
            on=["LogFilePath", "LogNumber"],
        )

    def common_log_data(self):
        """Extract common data to be joined to progress and summary dataframes.

        Model and Log come from the model file path if the log has one. Otherwise,
        Model comes from the model name, and Log is numbered if the log file has
        several runs.

        This could be cached in future and invalidated by .parse().
        """
        num_runs = Counter(logfile for logfile, _, _ in self.parsers)
        rows = []
        for logfile, lognumber, parser in self.parsers:
            header = parser.header_parser.get_summary()
            model_path = header.get("ModelFilePath")
            model_name = header.get("ModelName")
            row = {
                "LogFilePath": logfile,
                "LogNumber": lognumber,
                "ModelFilePath": model_path,
                "Seed": parser.header_parser.get_parameters().get("Seed", 0),
                "Version": header.get("Version"),
                "ModelFile": None,
                "Model": None,
            }
            if model_path is not None:
                row["ModelFile"] = Path(model_path).parts[-1].partition(".")[0]
                row["Model"] = row["ModelFile"]
            elif model_name not in (None, ""):
                row["Model"] = strip_model_extension(model_name)
            row["Log"] = strip_model_and_seed(row)
            if model_path is None and num_runs[logfile] > 1:
                row["Log"] += f"-{lognumber}"
            rows.append(row)
        return pd.DataFrame(rows).dropna(axis="columns", how="all")

    def summary(self, prettyparams=False):
        """Construct and return a summary dataframe for all parsed logs."""
        if not self.parsers:
            return pd.DataFrame()

        # summary = pd.DataFrame(
        #     [
        #         dict(parser.get_summary(), LogFilePath=logfile, LogNumber=lognumber)
        #         for logfile, lognumber, parser in self.parsers
        #     ],
        # )
        summary = pd.DataFrame(
            [
                dict(parser.get_summary(), LogFilePath=logfile, LogNumber=lognumber)
                for logfile, lognumber, parser in self.parsers
            ],
        )
        parameters = pd.DataFrame(
            [parser.header_parser.get_parameters() for _, _, parser in self.parsers],
        )
        # Fill defaults and add suffix to parameter columns.
        parameters = (
            fill_default_parameters_nosuffix(parameters.join(summary["Version"]))
            .drop(columns=["Version", "Seed"], errors="ignore")
            .rename(columns=lambda c: c + " (Parameter)")
        )
        # Convert parameters to categorical if required.
        if prettyparams:
            parameters = add_categorical_descriptions(parameters)
        summary = summary.join(parameters)
        summary = pd.merge(
            left=summary.drop(columns=["ModelFilePath", "Version"], errors="ignore"),
            right=self.common_log_data(),
            how="left",
            on=["LogFilePath", "LogNumber"],
        )
        return summary

    def multiobj_summary(
        self, add_from_summary: Union[str, Iterable[str]] = ()
    ) -> pd.DataFrame:
        """Construct and return a dataframe with a row for each optimization pass.

        Only runs of multi-objective models have optimization passes.

        Args:
            add_from_summary (str or iterable of str): Columns of `summary()` to add,
                with the values for the whole run, e.g. ["Model", "Runtime"]. If the
                optimization passes have a column with the same name, the one for the
                run is named e.g. "Work (Run)".

        Returns:
            pd.DataFrame: A data frame with the results of each optimization pass.

        """
        keys = ["LogFilePath", "LogNumber"]
        passes = pd.DataFrame(
            [
                dict(summary, LogFilePath=logfile, LogNumber=lognumber)
                for logfile, lognumber, parser in self.parsers
                for summary in parser.get_multiobj_summary()
            ],
        )
        if isinstance(add_from_summary, str):
            add_from_summary = [add_from_summary]
        columns = [c for c in dict.fromkeys(add_from_summary) if c not in keys]
        if passes.empty or not columns:
            return passes

        runs = self.summary()
        unknown = [column for column in columns if column not in runs.columns]
        if unknown:
            raise ValueError(f"Columns not found in summary(): {unknown}")
        return pd.merge(
            left=passes,
            right=runs[keys + columns],
            how="left",
            on=keys,
            suffixes=("", " (Run)"),
        )

    def parse_single_file(self, logfile: str, warnings_action: str) -> None:
        """Parse a single file. The log file may contain multiple run logs.

        A file with no Gurobi log in it is skipped, unless warnings_action is "raise".

        Parameters
        ----------
        logfile : str
            Filepath, as a string, for the Gurobi log to be parsed
        warnings_action : {"ignore", "warn", "raise"}
            Determines the action to take if certain warnings are found in the log.  The "warn" and "raise""
            options will issue a RuntimeWarning and RuntimeError respectively.
        """
        new_parser = functools.partial(
            self._SingleLogParser, write_to_dir=self.write_to_dir
        )

        parser = new_parser()
        subsequent = new_parser()
        warnings = Warnings(logfile, action=WarningAction(warnings_action))
        lognumber = 1
        with open(logfile) as infile:
            lines = (line.rstrip() for line in iter(infile))
            for line in lines:
                warnings.check(line)
                if not parser.parse(line):
                    assert not subsequent.started
                    if subsequent.parse(line):
                        # The current parser did not match but an empty parser
                        # matched a header line.
                        parser.close()
                        self.parsers.append((logfile, lognumber, parser))
                        lognumber += 1
                        parser = subsequent
                        subsequent = new_parser()

        if not parser.started:
            warnings.handle_no_log()
            return

        parser.close()
        self.parsers.append((logfile, lognumber, parser))

        assert all(parser.closed for _, _, parser in self.parsers)

    @classmethod
    def parse(
        cls,
        patterns: Union[PathOrPattern, Iterable[PathOrPattern]],
        write_to_dir=None,
        warnings_action="warn",
    ) -> "ParsedData":
        if write_to_dir:
            os.makedirs(write_to_dir, exist_ok=True)
        result = cls(write_to_dir=write_to_dir)
        if isinstance(patterns, (str, os.PathLike)):
            patterns = [patterns]
        str_patterns = [os.fspath(pattern) for pattern in patterns]
        logfiles = sorted(
            {logfile for pattern in str_patterns for logfile in _find_logfiles(pattern)}
        )
        if not logfiles:
            raise FileNotFoundError(f"No logfiles found in patterns: {str_patterns}")
        for logfile in logfiles:
            result.parse_single_file(logfile, warnings_action)
        return result

    @classmethod
    def get_dataframe(
        cls,
        logfiles: Union[PathOrPattern, Iterable[PathOrPattern]],
        timelines=False,
        prettyparams=False,
    ):
        result = cls.parse(logfiles)
        summary = result.summary(prettyparams=prettyparams)

        if not timelines:
            return summary

        return summary, dict(
            norel=result.progress("norel"),
            rootlp=result.progress("rootlp"),
            nodelog=result.progress("nodelog"),
            pretreesols=result.progress("pretreesols"),
        )


def parse(
    patterns: Union[PathOrPattern, Iterable[PathOrPattern]],
    write_to_dir=None,
    warnings_action="warn",
) -> ParsedData:
    """Main entry point function.

    Args:
        patterns (str or path-like): the log files to parse, given as a file, a
            directory, a glob pattern, or a list of these. A directory gives the
            .log files directly inside it, not those in subdirectories. In a pattern,
            ** matches any number of nested directories. Files with no Gurobi log
            in them are skipped with a warning.

        warnings_action : {"ignore", "warn", "raise"}
            Determines the action to take if certain warnings are found in the log.  The "warn" and "raise""
            options will issue a RuntimeWarning and RuntimeError respectively.
    """
    return ParsedData.parse(patterns, write_to_dir, warnings_action)


def get_dataframe(
    logfiles: Union[PathOrPattern, Iterable[PathOrPattern]],
    timelines=False,
    prettyparams=False,
):
    """Compatibility function for the legacy API.

    If one log file contains more than one run, all runs are parsed, each reported
    as a separate row in the summary and timelines dataframes.

    Args:
        logfiles (str or path-like): The log files to be parsed, given in any form
            accepted by `parse`.
        timelines (bool, optional): Return the norel, the relaxation, and the
            search tree progress if set to True. Defaults to False.
        prettyparams (bool, optional): Replace some parameter values with
            categorical labels.

    """
    return ParsedData.get_dataframe(
        logfiles, timelines=timelines, prettyparams=prettyparams
    )
