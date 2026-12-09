"""PDC donut menu API (Python).

Routes (HTTP API, payload format 2.0):
  GET /stores                -> list of stores        (Query: pk = "STORES")
  GET /stores/{store}/items  -> one store's menu       (Query: pk = "STORE#<store>")

Table design (single table, string keys):
  pk = "STORES"        sk = "STORE#<id>"   one row per store, for the store picker
  pk = "STORE#<id>"    sk = "META"         the store's name, location and currency
  pk = "STORE#<id>"    sk = "ITEM#<id>"    one row per donut the store sells
"""
import json
import os
import re
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

TABLE = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
STORE_ID = re.compile(r"^[a-z0-9-]{1,40}$")
HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Cache-Control": "max-age=60",
}


def _plain(value):
    """DynamoDB numbers arrive as Decimal; turn them into int/float for JSON."""
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def _response(status, body):
    return {"statusCode": status, "headers": HEADERS, "body": json.dumps(body)}


def _query_all(**kwargs):
    items, start = [], None
    while True:
        if start:
            kwargs["ExclusiveStartKey"] = start
        page = TABLE.query(**kwargs)
        items.extend(page.get("Items", []))
        start = page.get("LastEvaluatedKey")
        if not start:
            return items


def list_stores():
    rows = _query_all(KeyConditionExpression=Key("pk").eq("STORES"))
    stores = [
        {"id": r["sk"].split("#", 1)[1], "name": r.get("name"), "location": r.get("location")}
        for r in rows
    ]
    return _response(200, {"stores": _plain(stores)})


def store_items(store):
    store = (store or "").lower()
    if not STORE_ID.match(store):
        return _response(400, {"message": "Store id may use only letters, numbers and dashes."})

    # One Query returns the store's META row and all of its ITEM# rows.
    rows = _query_all(KeyConditionExpression=Key("pk").eq(f"STORE#{store}"))
    if not rows:
        return _response(404, {"message": f"No store called '{store}'."})

    meta = next((r for r in rows if r["sk"] == "META"), {})
    items = [
        {k: v for k, v in r.items() if k not in ("pk", "sk")} | {"id": r["sk"].split("#", 1)[1]}
        for r in rows
        if r["sk"].startswith("ITEM#")
    ]
    items.sort(key=lambda i: i.get("name", ""))
    body = {
        "store": {
            "id": store,
            "name": meta.get("name", store.title()),
            "location": meta.get("location"),
            "currency": meta.get("currency", "USD"),
        },
        "items": items,
    }
    return _response(200, _plain(body))


def handler(event, context):
    route = event.get("routeKey", "")
    try:
        if route == "GET /stores":
            return list_stores()
        if route == "GET /stores/{store}/items":
            return store_items((event.get("pathParameters") or {}).get("store"))
        return _response(404, {"message": f"Unknown route {route}"})
    except Exception as err:  # logged to CloudWatch; the browser gets a short message
        print("ERROR", repr(err))
        return _response(500, {"message": "Something went wrong loading the menu."})
