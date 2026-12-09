"""Loads data/items.json into the DynamoDB table.

Image URLs are stored as full URLs on the site (CloudFront), so the pipeline passes the site URL in.

Usage:  python scripts/seed.py --table <TableName> --site-url https://dxxxx.cloudfront.net
"""
import argparse
import json
from decimal import Decimal
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parent.parent


def rows(data, site_url):
    for store in data["stores"]:
        sid = store["id"]
        yield {"pk": "STORES", "sk": f"STORE#{sid}", "name": store["name"], "location": store["location"]}
        yield {"pk": f"STORE#{sid}", "sk": "META", "name": store["name"],
               "location": store["location"], "currency": store["currency"]}
        for item in store["items"]:
            yield {
                "pk": f"STORE#{sid}",
                "sk": f"ITEM#{item['id']}",
                "name": item["name"],
                "price": Decimal(str(item["price"])),
                "calories": item["calories"],
                "description": item["description"],
                "imageUrl": f"{site_url.rstrip('/')}/images/{item['image']}",
            }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--site-url", required=True)
    ap.add_argument("--region", default=None)
    args = ap.parse_args()

    data = json.loads((ROOT / "data" / "items.json").read_text(encoding="utf-8"))
    table = boto3.resource("dynamodb", region_name=args.region).Table(args.table)

    wanted = list(rows(data, args.site_url))
    keep = {(r["pk"], r["sk"]) for r in wanted}

    # remove rows that were deleted from items.json, so the table matches the file
    scan_kwargs = {"ProjectionExpression": "pk, sk"}
    stale = []
    while True:
        page = table.scan(**scan_kwargs)
        stale += [(r["pk"], r["sk"]) for r in page["Items"] if (r["pk"], r["sk"]) not in keep]
        if "LastEvaluatedKey" not in page:
            break
        scan_kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    with table.batch_writer() as batch:
        for pk, sk in stale:
            batch.delete_item(Key={"pk": pk, "sk": sk})
        for r in wanted:
            batch.put_item(Item=r)
    print(f"Seeded {len(wanted)} rows, removed {len(stale)} stale rows.")


if __name__ == "__main__":
    main()
