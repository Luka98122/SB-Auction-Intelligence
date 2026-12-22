"""Command line: python -m sbai {export,train,predict,inspect}"""

import argparse
import json
import sys


def main():
    parser = argparse.ArgumentParser(prog="sbai", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    export = commands.add_parser("export", help="copy the scraper's MySQL table to Parquet")
    export.add_argument("--out", default="data/sb_auctions_2026.parquet")

    train = commands.add_parser("train", help="train and evaluate on a Parquet dataset")
    train.add_argument("dataset", nargs="?", default="data/sb_auctions_2026.parquet")
    train.add_argument("--out", default="models/latest")

    for name, text in (("predict", "price one item"), ("inspect", "print everything stored in an item")):
        command = commands.add_parser(name, help=text)
        command.add_argument("item_bytes", help="base64 item_bytes from the API, or - for stdin")
        if name == "predict":
            command.add_argument("--model", default="models/latest")
            command.add_argument("--at", help="price as of this UTC time")

    args = parser.parse_args()
    if args.command == "export":
        from .export import export as run_export

        print(f"Exported {run_export(args.out):,} rows to {args.out}")
        return
    if args.command == "train":
        from .model import train as run_train

        metrics = run_train(args.dataset, args.out)
        for name in ("recent_median", "model"):
            m = metrics[name]
            print(f"{name:>14}: median error {m['median_error']:.1%}, within 10% {m['within_10pct']:.1%}, "
                  f"log-RMSE {m['log_rmse']:.4f}")
        return

    blob = sys.stdin.read() if args.item_bytes == "-" else args.item_bytes
    if args.command == "predict":
        from .model import predict

        print(json.dumps(predict(blob, args.model, args.at), indent=2, ensure_ascii=False))
    else:
        from .nbt import decode_item

        print(json.dumps(decode_item(blob), indent=2, ensure_ascii=False, default=repr))


if __name__ == "__main__":
    main()
