import argparse

import pandas as pd


def cli(glt_parse, argparse_kwargs):
    """Entry point function for command line interface

    Args:
        glt_parse: the parse function from gurobi_logtools (in case overloads are needed)
        argparse_kwargs: extra info to pass to argparse

    """
    parser = argparse.ArgumentParser(**argparse_kwargs)
    parser.add_argument("outfile", help="Output file name (.xlsx)", metavar="XLSXFILE")
    parser.add_argument(
        "logfiles",
        help="Gurobi log files, or directories to search recursively for .log files",
        nargs="+",
        metavar="LOGFILE",
    )
    parser.add_argument(
        "-t",
        "-p",
        "--timelines",
        "--progress",
        action="store_true",
        help="also store timelines (NoRel log, root LP, node log, and pre-tree solutions) "
        "in separate sheets",
    )
    parser.add_argument("--write-to-dir", help="rewrite logs to the given directory")
    args = parser.parse_args()

    result = glt_parse(args.logfiles, write_to_dir=args.write_to_dir)
    summary = result.summary()

    with pd.ExcelWriter(args.outfile) as writer:
        summary.to_excel(writer, sheet_name="Summary")
        if args.timelines:
            for tl in ["norel", "rootlp", "nodelog", "pretreesols"]:
                result.progress(tl).to_excel(writer, sheet_name=tl)

    print(f"extracted {len(summary)} log(s) to {args.outfile}")
