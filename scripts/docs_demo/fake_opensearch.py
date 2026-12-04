"""
An in-memory stand-in for the OpenSearch client, for the docs demo (scripts/docs_demo/run.py).

It answers the queries YakHack sends (term, terms, ids, range, exists, match_all, bool,
knn with a filter; sort, from/size, search_after, _source includes/excludes; the
aggregations terms, composite, top_hits and max), and keeps everything in memory.
It is not a search engine: no text analysis, scores only for knn. Not for production.
"""

from __future__ import annotations

import copy
import itertools
import json
import math
import threading
import uuid
from typing import Any, Dict, Iterable, List, Optional


class NotFound(Exception):
    """Shaped like opensearchpy's NotFoundError, as YakHack's _is_missing() checks it."""

    def __init__(self, what: str) -> None:
        super().__init__(f"NotFoundError(404, 'not_found', '{what}')")
        self.status_code = 404


_MISSING = object()


def _values(doc: Dict[str, Any], path: str) -> List[Any]:
    """Every value at a dotted path; lists are flattened, as OpenSearch indexes them."""
    current: List[Any] = [doc]
    for part in path.split("."):
        found: List[Any] = []
        for item in current:
            if isinstance(item, dict) and part in item:
                value = item[part]
                found.extend(value if isinstance(value, list) else [value])
            elif isinstance(item, list):
                for sub in item:
                    if isinstance(sub, dict) and part in sub:
                        value = sub[part]
                        found.extend(value if isinstance(value, list) else [value])
        current = found
    return [v for v in current if v is not None]


def _first(doc: Dict[str, Any], path: str) -> Any:
    values = _values(doc, path)
    return values[0] if values else _MISSING


def _eq(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return float(a) == float(b)
    return str(a) == str(b)


def matches(doc: Dict[str, Any], query: Optional[Dict[str, Any]], doc_id: str = "") -> bool:
    if not query:
        return True
    (kind, spec), = query.items()
    if kind == "match_all":
        return True
    if kind == "term":
        (field, value), = spec.items()
        value = value.get("value") if isinstance(value, dict) else value
        return any(_eq(v, value) for v in _values(doc, field))
    if kind == "terms":
        field, wanted = next((k, v) for k, v in spec.items() if k != "boost")
        return any(_eq(v, w) for v in _values(doc, field) for w in wanted)
    if kind == "ids":
        return doc_id in spec.get("values", [])
    if kind == "exists":
        return bool(_values(doc, spec["field"]))
    if kind == "range":
        (field, bounds), = spec.items()
        values = _values(doc, field)
        def ok(v: Any) -> bool:
            for op, limit in bounds.items():
                if op not in ("gt", "gte", "lt", "lte"):
                    continue
                a, b = (float(v), float(limit)) if isinstance(v, (int, float)) and isinstance(limit, (int, float)) else (str(v), str(limit))
                if (op == "gt" and not a > b) or (op == "gte" and not a >= b) or (op == "lt" and not a < b) or (op == "lte" and not a <= b):
                    return False
            return True
        return any(ok(v) for v in values)
    if kind == "bool":
        def listed(key: str) -> List[Dict[str, Any]]:
            part = spec.get(key) or []
            return part if isinstance(part, list) else [part]
        if not all(matches(doc, q, doc_id) for q in listed("filter") + listed("must")):
            return False
        if any(matches(doc, q, doc_id) for q in listed("must_not")):
            return False
        should = listed("should")
        if should:
            needed = spec.get("minimum_should_match", 0 if (listed("filter") or listed("must")) else 1)
            if sum(matches(doc, q, doc_id) for q in should) < int(needed):
                return False
        return True
    if kind in ("match", "match_phrase"):
        (field, value), = spec.items()
        value = value.get("query") if isinstance(value, dict) else value
        return any(str(value).lower() in str(v).lower() for v in _values(doc, field))
    raise ValueError(f"fake OpenSearch: query {kind} is not supported")


def _project(source: Dict[str, Any], spec: Any) -> Dict[str, Any]:
    if spec is None or spec is True:
        return copy.deepcopy(source)
    if spec is False:
        return {}
    includes = spec if isinstance(spec, list) else (spec.get("includes") or [])
    excludes = [] if isinstance(spec, list) else (spec.get("excludes") or [])
    out = copy.deepcopy(source) if not includes else {k: copy.deepcopy(v) for k, v in source.items()
                                                      if any(k == i or i.startswith(k + ".") or i == "*" for i in includes)}
    for key in excludes:
        out.pop(key, None)
    return out


def _sort_key(doc: Dict[str, Any], field: str) -> Any:
    value = _first(doc, field)
    if value is _MISSING:
        return (1, 0, "")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return (0, float(value), "")
    return (0, 0, str(value))


class _Indices:
    def __init__(self, store: "FakeOpenSearch") -> None:
        self.store = store

    def exists(self, index: str, **_: Any) -> bool:
        return index in self.store.indices_

    def create(self, index: str, body: Optional[Dict[str, Any]] = None, **_: Any) -> Dict[str, Any]:
        self.store.indices_.setdefault(index, {})
        self.store.mappings[index] = body or {}
        return {"acknowledged": True, "index": index}

    def put_mapping(self, index: str, body: Any = None, **_: Any) -> Dict[str, Any]:
        self.store.indices_.setdefault(index, {})
        return {"acknowledged": True}

    def refresh(self, index: Any = None, **_: Any) -> Dict[str, Any]:
        return {}

    def delete(self, index: str, **_: Any) -> Dict[str, Any]:
        self.store.indices_.pop(index, None)
        return {"acknowledged": True}

    def get_mapping(self, index: str, **_: Any) -> Dict[str, Any]:
        return {index: self.store.mappings.get(index, {})}


class _Cluster:
    def health(self, **_: Any) -> Dict[str, Any]:
        return {"status": "green", "cluster_name": "docs-demo", "number_of_nodes": 1}


class _Cat:
    def __init__(self, store: "FakeOpenSearch") -> None:
        self.store = store

    def indices(self, **_: Any) -> Any:
        return [{"index": name, "docs.count": str(len(docs)), "health": "green"} for name, docs in self.store.indices_.items()]


class FakeOpenSearch:
    def __init__(self) -> None:
        self.indices_: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self.mappings: Dict[str, Any] = {}
        self.indices = _Indices(self)
        self.cluster = _Cluster()
        self.cat = _Cat(self)
        self.lock = threading.RLock()
        self._seq = itertools.count(1)

    # documents

    def _docs(self, index: str, create: bool = False) -> Dict[str, Dict[str, Any]]:
        names = [n for n in self.indices_ if n == index] or ([n for n in self.indices_ if index.endswith("*") and n.startswith(index[:-1])])
        if not names:
            if create:
                self.indices_[index] = {}
                return self.indices_[index]
            raise NotFound(f"index_not_found_exception: {index}")
        if len(names) == 1:
            return self.indices_[names[0]]
        merged: Dict[str, Dict[str, Any]] = {}
        for n in names:
            merged.update(self.indices_[n])
        return merged

    def info(self, **_: Any) -> Dict[str, Any]:
        return {"version": {"number": "2.x-docs-demo"}}

    def ping(self, **_: Any) -> bool:
        return True

    def index(self, index: str, body: Dict[str, Any], id: Optional[str] = None, **_: Any) -> Dict[str, Any]:
        with self.lock:
            docs = self._docs(index, create=True)
            key = str(id) if id is not None else uuid.uuid4().hex[:20]
            result = "updated" if key in docs else "created"
            docs[key] = json.loads(json.dumps(body, default=str))
            return {"_id": key, "_index": index, "result": result, "_seq_no": next(self._seq), "_primary_term": 1}

    def create(self, index: str, id: str, body: Dict[str, Any], **kwargs: Any) -> Dict[str, Any]:
        if id in self._docs(index, create=True):
            raise Exception("version_conflict_engine_exception: document already exists (409)")
        return self.index(index, body, id=id, **kwargs)

    def get(self, index: str, id: str, **_: Any) -> Dict[str, Any]:
        with self.lock:
            docs = self._docs(index)
            if str(id) not in docs:
                raise NotFound(f"document {id} not_found")
            return {"_index": index, "_id": str(id), "found": True, "_source": copy.deepcopy(docs[str(id)]),
                    "_seq_no": 1, "_primary_term": 1}

    def exists(self, index: str, id: str, **_: Any) -> bool:
        try:
            return str(id) in self._docs(index)
        except NotFound:
            return False

    def delete(self, index: str, id: str, **_: Any) -> Dict[str, Any]:
        with self.lock:
            docs = self._docs(index)
            if str(id) not in docs:
                raise NotFound(f"document {id} not_found")
            del docs[str(id)]
            return {"result": "deleted"}

    def update(self, index: str, id: str, body: Dict[str, Any], **_: Any) -> Dict[str, Any]:
        with self.lock:
            docs = self._docs(index)
            if str(id) not in docs:
                if body.get("doc_as_upsert") or "upsert" in body:
                    docs[str(id)] = copy.deepcopy(body.get("upsert") or body.get("doc") or {})
                    return {"result": "created"}
                raise NotFound(f"document {id} not_found")
            if "doc" in body:
                _merge(docs[str(id)], json.loads(json.dumps(body["doc"], default=str)))
            elif "script" in body:
                raise ValueError("fake OpenSearch: scripted updates are not supported")
            return {"result": "updated"}

    def delete_by_query(self, index: str, body: Dict[str, Any], **_: Any) -> Dict[str, Any]:
        with self.lock:
            docs = self._docs(index)
            gone = [k for k, d in docs.items() if matches(d, body.get("query"), k)]
            for key in gone:
                del docs[key]
            return {"deleted": len(gone)}

    def count(self, index: str, body: Optional[Dict[str, Any]] = None, **_: Any) -> Dict[str, Any]:
        docs = self._docs(index)
        return {"count": sum(matches(d, (body or {}).get("query"), k) for k, d in docs.items())}

    def bulk(self, body: Any, index: Optional[str] = None, **_: Any) -> Dict[str, Any]:
        lines = body.splitlines() if isinstance(body, str) else list(body)
        lines = [json.loads(line) if isinstance(line, (str, bytes)) else line for line in lines if line]
        items = []
        i = 0
        while i < len(lines):
            (op, meta), = lines[i].items()
            target, key = meta.get("_index", index), meta.get("_id")
            if op == "delete":
                try:
                    self.delete(target, key)
                except NotFound:
                    pass
                items.append({op: {"_id": key, "status": 200}})
                i += 1
                continue
            source = lines[i + 1]
            if op == "update":
                self.update(target, key, source)
            else:
                self.index(target, source, id=key)
            items.append({op: {"_id": key, "status": 201}})
            i += 2
        return {"errors": False, "items": items, "took": 1}

    # search

    def search(self, index: str = "", body: Optional[Dict[str, Any]] = None, **params: Any) -> Dict[str, Any]:
        body = copy.deepcopy(body or {})
        if "size" in params:
            body.setdefault("size", int(params["size"]))
        with self.lock:
            docs = list(self._docs(index).items())
        query = body.get("query") or {}
        scored: List[tuple] = []
        if "knn" in query:
            (field, spec), = query["knn"].items()
            vector = spec["vector"]
            for key, doc in docs:
                if not matches(doc, spec.get("filter"), key):
                    continue
                stored = doc.get(field)
                if not stored:
                    continue
                score = sum(a * b for a, b in zip(vector, stored)) + 1.0  # innerproduct, shifted like OpenSearch
                scored.append((score, key, doc))
            scored.sort(key=lambda t: t[0], reverse=True)
            scored = scored[: int(spec.get("k", 10))]
        else:
            scored = [(1.0, k, d) for k, d in docs if matches(d, query, k)]

        sort = body.get("sort")
        sort_values: Dict[str, List[Any]] = {}
        if sort:
            for item in reversed(sort if isinstance(sort, list) else [sort]):
                field, order = (item, "asc") if isinstance(item, str) else next(iter(item.items()))
                order = order.get("order", "asc") if isinstance(order, dict) else order
                if field == "_score":
                    scored.sort(key=lambda t: t[0], reverse=order == "desc")
                else:
                    scored.sort(key=lambda t: _sort_key(t[2], field), reverse=order == "desc")
            fields = [(s if isinstance(s, str) else next(iter(s))) for s in (sort if isinstance(sort, list) else [sort])]
            for _, key, doc in scored:
                sort_values[key] = [(None if (v := _first(doc, f)) is _MISSING else v) for f in fields]
            after = body.get("search_after")
            if after is not None:
                def beyond(t: tuple) -> bool:
                    keys = [_sort_key(t[2], f) for f in fields]
                    wanted = [_sort_key({"x": a}, "x") for a in after]
                    return keys > wanted
                scored = [t for t in scored if beyond(t)]

        total = len(scored)
        start = int(body.get("from", 0))
        size = int(body.get("size", 10))
        page = scored[start:start + size]
        hits = []
        for score, key, doc in page:
            hit = {"_index": index, "_id": key, "_score": score, "_source": _project(doc, body.get("_source"))}
            if sort:
                hit["sort"] = sort_values[key]
            hits.append(hit)
        out: Dict[str, Any] = {"took": 1, "timed_out": False,
                               "hits": {"total": {"value": total, "relation": "eq"}, "max_score": None, "hits": hits}}
        aggs = body.get("aggs") or body.get("aggregations")
        if aggs:
            out["aggregations"] = _aggregate(aggs, [(k, d) for _, k, d in scored], index)
        return out


def _merge(target: Dict[str, Any], changes: Dict[str, Any]) -> None:
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _merge(target[key], value)
        else:
            target[key] = value


def _aggregate(aggs: Dict[str, Any], docs: List[tuple], index: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for name, spec in aggs.items():
        sub = spec.get("aggs") or spec.get("aggregations")
        if "terms" in spec:
            field = spec["terms"]["field"]
            groups: Dict[Any, List[tuple]] = {}
            for key, doc in docs:
                for value in dict.fromkeys(str(v) if not isinstance(v, (int, float)) else v for v in _values(doc, field)):
                    groups.setdefault(value, []).append((key, doc))
            ordered = sorted(groups.items(), key=lambda kv: (-len(kv[1]), str(kv[0])))[: int(spec["terms"].get("size", 10))]
            buckets = []
            for value, members in ordered:
                bucket = {"key": value, "doc_count": len(members)}
                if sub:
                    bucket.update(_aggregate(sub, members, index))
                buckets.append(bucket)
            out[name] = {"buckets": buckets}
        elif "composite" in spec:
            sources = spec["composite"]["sources"]
            names = [next(iter(s)) for s in sources]
            fields = [next(iter(s.values()))["terms"]["field"] for s in sources]
            groups = {}
            for key, doc in docs:
                combo = tuple(_first(doc, f) for f in fields)
                if _MISSING in combo:
                    continue
                groups.setdefault(combo, []).append((key, doc))
            ordered = sorted(groups.items(), key=lambda kv: [str(v) for v in kv[0]])
            after = spec["composite"].get("after")
            if after:
                mark = [str(after[n]) for n in names]
                ordered = [kv for kv in ordered if [str(v) for v in kv[0]] > mark]
            page = ordered[: int(spec["composite"].get("size", 10))]
            buckets = []
            for combo, members in page:
                bucket = {"key": dict(zip(names, combo)), "doc_count": len(members)}
                if sub:
                    bucket.update(_aggregate(sub, members, index))
                buckets.append(bucket)
            result: Dict[str, Any] = {"buckets": buckets}
            if buckets and len(page) == int(spec["composite"].get("size", 10)):
                result["after_key"] = buckets[-1]["key"]
            out[name] = result
        elif "top_hits" in spec:
            th = spec["top_hits"]
            members = list(docs)
            for item in reversed(th.get("sort") or []):
                field, order = (item, "asc") if isinstance(item, str) else next(iter(item.items()))
                order = order.get("order", "asc") if isinstance(order, dict) else order
                members.sort(key=lambda t: _sort_key(t[1], field), reverse=order == "desc")
            hits = [{"_index": index, "_id": k, "_source": _project(d, th.get("_source"))} for k, d in members[: int(th.get("size", 3))]]
            out[name] = {"hits": {"total": {"value": len(members)}, "hits": hits}}
        elif "max" in spec or "min" in spec:
            op = "max" if "max" in spec else "min"
            values = [float(v) for _, d in docs for v in _values(d, spec[op]["field"]) if isinstance(v, (int, float))]
            out[name] = {"value": (max if op == "max" else min)(values) if values else None}
        elif "value_count" in spec or "cardinality" in spec:
            op = "value_count" if "value_count" in spec else "cardinality"
            values = [v for _, d in docs for v in _values(d, spec[op]["field"])]
            out[name] = {"value": len(values) if op == "value_count" else len({json.dumps(v, default=str) for v in values})}
        else:
            raise ValueError(f"fake OpenSearch: aggregation {list(spec)} is not supported")
    return out


class FakeEmbeddingModel:
    """A deterministic bag-of-words embedding, normalised: similar words, similar vectors. Not semantic."""

    DIM = 256

    def get_sentence_embedding_dimension(self) -> int:
        return self.DIM

    def _one(self, text: str) -> List[float]:
        import hashlib
        import re

        vector = [0.0] * self.DIM
        words = re.findall(r"\w+", str(text).lower())
        for word in words:
            stem = word[:6]
            h = int(hashlib.md5(stem.encode()).hexdigest(), 16)
            vector[h % self.DIM] += 1.0 if len(word) > 3 else 0.3
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]

    def encode(self, sentences: Any, **kwargs: Any) -> Any:
        import numpy as np

        single = isinstance(sentences, str)
        rows = [self._one(s) for s in ([sentences] if single else list(sentences))]
        array = np.array(rows, dtype="float32")
        if kwargs.get("convert_to_tensor"):
            import torch

            array = torch.tensor(array)
        return array[0] if single else array


def iter_all(store: FakeOpenSearch, index: str) -> Iterable[Dict[str, Any]]:
    return list(store.indices_.get(index, {}).values())
