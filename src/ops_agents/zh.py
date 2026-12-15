"""Pass multiple quoted questions to continue a local conversation."""

import argparse
import json

from .graph import ask
from .zh_graph import build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("questions", nargs="+")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    graph = build()
    for q in args.questions:
        result = ask(graph, q, "cli")
        print(">", q)
        print(result["answer"])
        if args.verbose:
            print(json.dumps(result["trace"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
