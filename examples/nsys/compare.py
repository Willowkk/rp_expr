r"""Compare two main-thread NVTX timelines from the repository root.

    python -m examples.nsys.compare left.nsys-rep right.sqlite
    python -m examples.nsys.compare left.sqlite right.sqlite \
        --left-pid 42 --left-window 100 200 --right-pid 73 --right-window 300 450

Choose equivalent windows in each report's own nanosecond time base.
Different annotation granularity can change the score even for similar work.
"""

import argparse
import sqlite3

from rp_expr import get_deduped_structural_diff

from .timeline import extract_python_main_timeline


def encode_pair(left: list[str], right: list[str]) -> tuple[list[int], list[int]]:
    """Assign one shared ID per complete event name across both reports."""
    vocab: dict[str, int] = {}

    def encode(names):
        return [vocab.setdefault(name, len(vocab)) for name in names]

    return encode(left), encode(right)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    for side in ("left", "right"):
        parser.add_argument(side)
        parser.add_argument(f"--{side}-pid", type=int)
        parser.add_argument(f"--{side}-window", nargs=2, type=int, metavar=("START", "END"))
    args = parser.parse_args(argv)

    try:
        left = extract_python_main_timeline(
            args.left,
            args.left_pid,
            tuple(args.left_window) if args.left_window else None,
        )
        right = extract_python_main_timeline(
            args.right,
            args.right_pid,
            tuple(args.right_window) if args.right_window else None,
        )
    except (OSError, sqlite3.Error, RuntimeError, ValueError) as exc:
        parser.error(str(exc))

    left_ids, right_ids = encode_pair(left, right)
    print(get_deduped_structural_diff(left_ids, right_ids))


if __name__ == "__main__":
    main()
