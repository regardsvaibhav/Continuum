"""Operational store: balances, reservations, plans, approvals and audit.

DynamoDB owns these items in AWS. LocalRepo mirrors the same key design and
conditional transaction semantics in memory so the app and tests run offline.

Keys
  FAC#<fac>       POS#<prod>#<lot>     stock position (GSI1: PROD#<prod> / FAC#<fac>#<lot>)
  PLAN#<id>       REV#<nnn>            plan revision
  IDX#PLAN        <planId>             plan index row
  APPROVAL#<id>   META
  TRANSFER#<id>   META                 (IDX#TRANSFER index row)
  REQ#<id>        META                 idempotency record
  SCEN#<id>       META
  AUDIT           <iso>#<id>
  QUAR            <eventId>            quarantined input rows
  LINEAGE         <eventId>
  META            SNAPSHOT

Transaction ops
  {"put": item, "ifNotExists": bool}
  {"update": (pk, sk), "add": {f: n}, "set": {f: v}, "expect": {f: v},
   "atLeast": {f: n}, "mustExist": bool}
"""
from __future__ import annotations

import copy
import json
import os
import threading
from decimal import Decimal


class ConflictError(Exception):
    def __init__(self, index: int, reasons=None):
        super().__init__(f"condition failed on op {index}")
        self.index = index
        self.reasons = reasons or []


def _plain(x):
    if isinstance(x, list):
        return [_plain(v) for v in x]
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, Decimal):
        return int(x) if x == x.to_integral_value() else float(x)
    return x


# ===================================================================== local
class LocalRepo:
    kind = "local"

    def __init__(self, path: str | None = None):
        self._items: dict[tuple, dict] = {}
        self._lock = threading.RLock()
        self._path = path
        if path and os.path.exists(path):
            for it in json.loads(open(path, encoding="utf-8").read()):
                self._items[(it["pk"], it["sk"])] = it

    def _save(self):
        if self._path:
            with open(self._path + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(list(self._items.values()), fh)
            os.replace(self._path + ".tmp", self._path)

    def get(self, pk, sk):
        with self._lock:
            it = self._items.get((pk, sk))
            return copy.deepcopy(it) if it else None

    def put(self, item, if_not_exists=False):
        try:
            self.transact([{"put": item, "ifNotExists": if_not_exists}])
            return True
        except ConflictError:
            return False

    def query(self, pk, prefix="", newest_first=False, limit=None):
        with self._lock:
            rows = [copy.deepcopy(v) for (p, s), v in self._items.items() if p == pk and s.startswith(prefix)]
        rows.sort(key=lambda r: r["sk"], reverse=newest_first)
        return rows[:limit] if limit else rows

    def by_product(self, prod):
        key = f"PROD#{prod}"
        with self._lock:
            return [copy.deepcopy(v) for v in self._items.values() if v.get("gsi1pk") == key]

    def transact(self, ops):
        with self._lock:
            staged = {}

            def cur(k):
                return staged[k] if k in staged else self._items.get(k)

            for i, op in enumerate(ops):
                if "put" in op:
                    item = copy.deepcopy(op["put"])
                    k = (item["pk"], item["sk"])
                    if op.get("ifNotExists") and cur(k) is not None:
                        raise ConflictError(i, ["ConditionalCheckFailed"])
                    staged[k] = item
                else:
                    k = tuple(op["update"])
                    old = cur(k)
                    if old is None and (op.get("mustExist") or op.get("expect") or op.get("atLeast")):
                        raise ConflictError(i, ["ConditionalCheckFailed"])
                    new = copy.deepcopy(old) if old else {"pk": k[0], "sk": k[1]}
                    for f, v in (op.get("expect") or {}).items():
                        if new.get(f) != v:
                            raise ConflictError(i, ["ConditionalCheckFailed"])
                    for f, v in (op.get("atLeast") or {}).items():
                        if (new.get(f) or 0) < v:
                            raise ConflictError(i, ["ConditionalCheckFailed"])
                    for f, v in (op.get("add") or {}).items():
                        new[f] = (new.get(f) or 0) + v
                    for f, v in (op.get("set") or {}).items():
                        new[f] = copy.deepcopy(v)
                    staged[k] = new
            self._items.update(staged)
            self._save()

    def reset(self, items):
        with self._lock:
            self._items = {(it["pk"], it["sk"]): copy.deepcopy(it) for it in items}
            self._save()


# ==================================================================== dynamo
class DynamoRepo:
    kind = "dynamodb"

    def __init__(self, table_name: str):
        import boto3
        from boto3.dynamodb.types import TypeSerializer
        self._ddb = boto3.resource("dynamodb")
        self._client = boto3.client("dynamodb")
        self._table = self._ddb.Table(table_name)
        self._name = table_name
        self._ser = TypeSerializer()

    @staticmethod
    def _dec(x):
        return json.loads(json.dumps(x, default=str), parse_float=Decimal)

    def _av(self, v):
        return self._ser.serialize(self._dec(v))

    def get(self, pk, sk):
        r = self._table.get_item(Key={"pk": pk, "sk": sk}, ConsistentRead=True)
        return _plain(r["Item"]) if "Item" in r else None

    def put(self, item, if_not_exists=False):
        try:
            self.transact([{"put": item, "ifNotExists": if_not_exists}])
            return True
        except ConflictError:
            return False

    def query(self, pk, prefix="", newest_first=False, limit=None):
        from boto3.dynamodb.conditions import Key
        cond = Key("pk").eq(pk) & Key("sk").begins_with(prefix) if prefix else Key("pk").eq(pk)
        kw = {"KeyConditionExpression": cond, "ScanIndexForward": not newest_first, "ConsistentRead": True}
        if limit:
            kw["Limit"] = limit
        out = []
        while True:
            r = self._table.query(**kw)
            out += r["Items"]
            if limit and len(out) >= limit or "LastEvaluatedKey" not in r:
                break
            kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]
        return _plain(out[:limit] if limit else out)

    def by_product(self, prod):
        from boto3.dynamodb.conditions import Key
        kw = {"IndexName": "gsi1", "KeyConditionExpression": Key("gsi1pk").eq(f"PROD#{prod}")}
        out = []
        while True:
            r = self._table.query(**kw)
            out += r["Items"]
            if "LastEvaluatedKey" not in r:
                break
            kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]
        return _plain(out)

    def transact(self, ops):
        items = []
        for op in ops:
            if "put" in op:
                p = {"TableName": self._name, "Item": {k: self._av(v) for k, v in op["put"].items()}}
                if op.get("ifNotExists"):
                    p["ConditionExpression"] = "attribute_not_exists(pk)"
                items.append({"Put": p})
                continue
            pk, sk = op["update"]
            names, values, sets, conds = {}, {}, [], []
            n = 0
            for f, v in (op.get("add") or {}).items():
                n += 1
                names[f"#f{n}"] = f
                values[f":a{n}"] = self._av(v)
                values[":zero"] = self._av(0)
                sets.append(f"#f{n} = if_not_exists(#f{n}, :zero) + :a{n}")
            for f, v in (op.get("set") or {}).items():
                n += 1
                names[f"#f{n}"] = f
                values[f":s{n}"] = self._av(v)
                sets.append(f"#f{n} = :s{n}")
            for f, v in (op.get("expect") or {}).items():
                n += 1
                names[f"#f{n}"] = f
                values[f":e{n}"] = self._av(v)
                conds.append(f"#f{n} = :e{n}")
            for f, v in (op.get("atLeast") or {}).items():
                n += 1
                names[f"#f{n}"] = f
                values[f":m{n}"] = self._av(v)
                conds.append(f"#f{n} >= :m{n}")
            if op.get("mustExist"):
                conds.append("attribute_exists(pk)")
            u = {"TableName": self._name, "Key": {"pk": self._av(pk), "sk": self._av(sk)},
                 "UpdateExpression": "SET " + ", ".join(sets), "ExpressionAttributeNames": names}
            if values:
                u["ExpressionAttributeValues"] = values
            if conds:
                u["ConditionExpression"] = " AND ".join(conds)
            items.append({"Update": u})
        try:
            self._client.transact_write_items(TransactItems=items)
        except self._client.exceptions.TransactionCanceledException as e:
            reasons = e.response.get("CancellationReasons", [])
            idx = next((i for i, r in enumerate(reasons) if r.get("Code") not in (None, "None")), 0)
            raise ConflictError(idx, [r.get("Code") for r in reasons])

    def reset(self, items):
        if os.getenv("AWS_LAMBDA_FUNCTION_NAME") or os.getenv("CONTINUUM_TEST_RESET") != "1":
            raise RuntimeError("DynamoDB reset is only available in isolated tests.")
        scan_kw = {"ProjectionExpression": "pk, sk"}
        with self._table.batch_writer() as bw:
            while True:
                r = self._table.scan(**scan_kw)
                for it in r["Items"]:
                    bw.delete_item(Key={"pk": it["pk"], "sk": it["sk"]})
                if "LastEvaluatedKey" not in r:
                    break
                scan_kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]
        with self._table.batch_writer() as bw:
            for it in items:
                bw.put_item(Item=self._dec(it))


_repo = None


def get_repo():
    global _repo
    if _repo is None:
        table = os.environ.get("TABLE_NAME")
        if table:
            _repo = DynamoRepo(table)
        else:
            _repo = LocalRepo(os.environ.get("LOCAL_DB_PATH"))
    return _repo
