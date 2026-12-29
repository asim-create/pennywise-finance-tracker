"""Command-line interface for Pennywise."""
from __future__ import annotations

import argparse
from datetime import date

from .storage import (
    add_transaction, delete_transaction, export_csv,
    list_transactions, monthly_summary,
)


def money(cents: int) -> str:
    return f"{cents / 100:,.2f}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pennywise",
        description="A simple local-first personal finance tracker.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="Add an income or expense.")
    add.add_argument("--type", choices=["income", "expense"], required=True)
    add.add_argument("--amount", required=True, help="Amount, e.g. 12.50")
    add.add_argument("--category", required=True)
    add.add_argument("--description", default="")
    add.add_argument("--date", dest="transaction_date", help="YYYY-MM-DD (defaults to today)")

    listing = sub.add_parser("list", help="List transactions.")
    listing.add_argument("--month", help="Filter by YYYY-MM.")
    listing.add_argument("--type", choices=["income", "expense"])

    summary = sub.add_parser("summary", help="Show a monthly summary.")
    summary.add_argument("--month", default=date.today().strftime("%Y-%m"))

    delete = sub.add_parser("delete", help="Delete a transaction by ID.")
    delete.add_argument("id", type=int)

    export = sub.add_parser("export", help="Export transactions to CSV.")
    export.add_argument("--output", default="transactions.csv")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "add":
            transaction_id = add_transaction(
                args.type, args.amount, args.category,
                args.description, args.transaction_date,
            )
            print(f"Added {args.type} transaction #{transaction_id}.")
        elif args.command == "list":
            rows = list_transactions(args.month, args.type)
            if not rows:
                print("No transactions found.")
                return
            print(f"{'ID':>4}  {'DATE':10}  {'TYPE':7}  {'AMOUNT':>12}  CATEGORY  DESCRIPTION")
            for row in rows:
                print(
                    f'{row["id"]:>4}  {row["transaction_date"]:10}  '
                    f'{row["kind"]:7}  {money(row["amount_cents"]):>12}  '
                    f'{row["category"]}  {row["description"]}'
                )
        elif args.command == "summary":
            report = monthly_summary(args.month)
            print(f"Summary for {report['month']}")
            print(f"Income:   {money(report['income_cents'])}")
            print(f"Expenses: {money(report['expense_cents'])}")
            print(f"Net:      {money(report['net_cents'])}")
            if report["expense_categories"]:
                print("Expenses by category:")
                for category, cents in sorted(report["expense_categories"].items()):
                    print(f"  {category}: {money(cents)}")
        elif args.command == "delete":
            if delete_transaction(args.id):
                print(f"Deleted transaction #{args.id}.")
            else:
                print(f"Transaction #{args.id} was not found.")
        elif args.command == "export":
            count = export_csv(args.output)
            print(f"Exported {count} transaction(s) to {args.output}.")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
