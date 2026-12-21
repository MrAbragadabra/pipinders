"""Offline-only, additive import of published seasons I and II into Profiles.

No HTTP endpoint. Never creates accounts, sessions, or season III data.
The operator explicitly reviews every historical identity before writing.
"""
import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
from pathlib import Path
from uuid import UUID

from .media import Local
from .ydb_store import materialize, records, template, Conflict, catalog_size

ROOT = Path(__file__).resolve().parents[1]
SEASONS = (1, 2)
METRICS = {"ticks", "walkCm", "mined", "mobs", "kills", "jumps", "deaths"}
RESOURCE = re.compile(r"[a-z0-9_.-]+:[a-z0-9_./-]+")
ARCHIVE_PREFIX = "archive:"


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def valid_id(value):
    return isinstance(value, str) and RESOURCE.fullmatch(value) is not None


def load_history(folder):
    result = {}
    for season in SEASONS:
        path = Path(folder) / f"season-{season}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        if set(data) != {"schema", "season", "pack", "players", "categories", "catalog"} or data["schema"] != 1 or data["season"] != season:
            raise ValueError(f"Invalid history schema: season {season}")
        if not isinstance(data["players"], list) or not data["players"] or not isinstance(data["catalog"], dict) or not isinstance(data["categories"], dict):
            raise ValueError("Invalid history collections")
        names, earned = set(), set()
        for p in data["players"]:
            if set(p) != {"nickname", "stats", "earned"} or not isinstance(p["nickname"], str) or not p["nickname"] or len(p["nickname"]) > 64 or p["nickname"] in names:
                raise ValueError("Invalid or duplicate historical nickname")
            names.add(p["nickname"])
            if set(p["stats"]) != METRICS or any(type(v) is not int or not 0 <= v < 2**53 for v in p["stats"].values()):
                raise ValueError("Invalid historical stats")
            if not isinstance(p["earned"], list) or any(not valid_id(key) for key in p["earned"]) or len(set(p["earned"])) != len(p["earned"]) or not set(p["earned"]) <= data["catalog"].keys():
                raise ValueError("Invalid earned achievements")
            earned.update(p["earned"])
        counts = {}
        for key, a in data["catalog"].items():
            if not valid_id(key) or not isinstance(a, dict) or set(a) != {"title", "root", "hidden"} or not isinstance(a["title"], str) or not a["title"] or type(a["hidden"]) is not bool or not valid_id(a["root"]) or a["root"] not in data["categories"] or (a["hidden"] and key not in earned):
                raise ValueError("Invalid historical catalog")
            counts[a["root"]] = counts.get(a["root"], 0) + 1
        for key, c in data["categories"].items():
            if not valid_id(key) or not isinstance(c, dict) or set(c) != {"title", "total"} or not isinstance(c["title"], str) or not c["title"] or type(c["total"]) is not int or c["total"] <= 0 or counts.get(key, 0) > c["total"]:
                raise ValueError("Invalid historical category")
        result[season] = data
    return result


def identities(db):
    return {row["id"]: row["name"] for row in db.execute(
        "SELECT p.id,p.name FROM players p JOIN members m ON m.id=p.id")}


def mapping_template(db, history):
    accounts = identities(db)
    return {"schema": 1, "accounts": [{"uuid": uid, "name": name} for uid, name in sorted(accounts.items())], "seasons": {
        str(season): [{"nickname": p["nickname"], "account": "REVIEW",
                       "candidates": [{"uuid": uid, "name": name} for uid, name in sorted(accounts.items())
                                      if name.casefold() == p["nickname"].casefold()]}
                      for p in data["players"]]
        for season, data in history.items()}}


def validate_mapping(db, history, mapping):
    if not isinstance(mapping, dict) or not {"schema", "seasons"} <= set(mapping) or set(mapping) - {"schema", "seasons", "accounts"} or mapping["schema"] != 1 or not isinstance(mapping["seasons"], dict) or set(mapping["seasons"]) != {"1", "2"}:
        raise ValueError("Mapping must explicitly cover seasons I and II")
    accounts = identities(db)
    resolved = {}
    for season, data in history.items():
        expected = {p["nickname"] for p in data["players"]}
        entries = mapping["seasons"][str(season)]
        if not isinstance(entries, list):
            raise ValueError("Invalid mapping entries")
        seen, used = set(), set()
        for entry in entries:
            if not isinstance(entry, dict) or not {"nickname", "account"} <= set(entry) or set(entry) - {"nickname", "account", "candidates"}:
                raise ValueError("Invalid mapping entry")
            nick, uid = entry["nickname"], entry["account"]
            if not isinstance(nick, str) or nick not in expected or nick in seen:
                raise ValueError("Unknown or duplicate historical nickname")
            seen.add(nick)
            if uid is not None:
                if not isinstance(uid, str) or uid == "REVIEW":
                    raise ValueError(f"Review required: S{season} {nick}")
                try:
                    parsed = UUID(uid)
                except (ValueError, AttributeError) as exc:
                    raise ValueError("Invalid account UUID") from exc
                if str(parsed) != uid or parsed.version != 4 or uid not in accounts:
                    raise ValueError(f"Account must be an existing licensed profile: S{season} {nick}")
                if uid in used:
                    raise ValueError(f"Account linked twice in season {season}")
                used.add(uid)
            resolved[(season, nick)] = uid
        if seen != expected:
            raise ValueError(f"Mapping incomplete for season {season}")
    return resolved


def archive_owner(season, nick):
    # Not a UUID, not a member, not an account; never accepted by the login API.
    return ARCHIVE_PREFIX + digest([season, nick])


def desired_rows(history, links):
    """The public historical source is authoritative; never invent hidden definitions."""
    result = {"seasons": {}, "player_seasons": {}, "season_categories": {}, "achievement_catalog": {}}
    for season, data in history.items():
        # Exact season dates were not published. 0 is an explicit unknown-date sentinel.
        result["seasons"][(season,)] = dict(id=season, started_at=0, ended_at=0)
        for root, tab in data["categories"].items():
            result["season_categories"][(season, root)] = dict(season=season, root=root, title=tab["title"], total=tab["total"])
        for aid, a in data["catalog"].items():
            if not a["hidden"]:
                result["achievement_catalog"][(season, aid)] = dict(season=season, id=aid, title=a["title"], root=a["root"])
        for player in data["players"]:
            nick = player["nickname"]
            owner = links[(season, nick)] or archive_owner(season, nick)
            awards = [dict(id=aid, title=data["catalog"][aid]["title"], root=data["catalog"][aid]["root"])
                      for aid in sorted(player["earned"])]
            result["player_seasons"][(season, owner)] = dict(season=season, owner=owner, stats=canonical(player["stats"]),
                                                              awards=canonical(awards), updated_at=0)
    return result


KEYS = {"seasons": ("id",), "player_seasons": ("season", "owner"),
        "season_categories": ("season", "root"), "achievement_catalog": ("season", "id")}


def existing_rows(db, table):
    keys = KEYS[table]
    return {tuple(row[k] for k in keys): dict(row)
            for row in db.execute(f"SELECT * FROM {table} WHERE {keys[0]} IN (1,2)")}


def stage(db, history, mapping):
    """Mutate only a disposable projection. Reject conflicts and prior remappings."""
    active = db.execute("SELECT active_season FROM settings WHERE id=1").fetchone()
    if not active or active[0] <= 2:
        raise ValueError("Archive import requires an active season newer than II")
    links = validate_mapping(db, history, mapping)
    desired = desired_rows(history, links)
    existing = {table: existing_rows(db, table) for table in KEYS}
    promotions = {}
    for (season, nick), uid in links.items():
        if uid is None:
            continue
        old, new = (season, archive_owner(season, nick)), (season, uid)
        if old in existing["player_seasons"]:
            expected_old = desired["player_seasons"][new] | {"owner": old[1]}
            if existing["player_seasons"][old] != expected_old or new in existing["player_seasons"]:
                raise ValueError("Conflicting prior archive link")
            promotions[old] = new
    for table, rows in existing.items():
        for key, row in rows.items():
            if table == "player_seasons" and key in promotions:
                continue
            if key not in desired[table] or row != desired[table][key]:
                raise ValueError(f"Conflicting existing historical data in {table}; no changes applied")
    deleted = 0
    for old in promotions:
        db.execute("DELETE FROM player_seasons WHERE season=? AND owner=?", old)
        deleted += 1
    additions = {}
    for table, rows in desired.items():
        additions[table] = 0
        for key, row in rows.items():
            if key in existing[table]:
                continue
            fields = tuple(row)
            db.execute(f"INSERT INTO {table} ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)})",
                       [row[k] for k in fields])
            additions[table] += 1
    # DELETE has no existing revision trigger; promotion includes an INSERT trigger.
    # No extra bump needed; all promotions insert one row.
    summary = {"seasons": {}}
    for season, data in history.items():
        linked = sum(links[(season, p["nickname"])] is not None for p in data["players"])
        summary["seasons"][str(season)] = dict(players=len(data["players"]), linked=linked,
            archive_only=len(data["players"])-linked, completions=sum(len(p["earned"]) for p in data["players"]),
            public_catalog=sum(not a["hidden"] for a in data["catalog"].values()), categories=len(data["categories"]))
    summary.update(additions=additions, archive_promotions=deleted)
    # Bind approval to data, mapping, target names and planned delta, not the
    # volatile heartbeat revision. The actual commit still uses revision CAS.
    account_names = identities(db)
    approval = digest({"history": history, "links": [[s, n, u, account_names.get(u)] for (s,n),u in sorted(links.items())],
                       "summary": summary})
    return summary, approval


def delta(original, staged):
    upserts = {k:v for k,v in staged.items() if original.get(k) != v}
    deletes = sorted(original.keys() - staged.keys())
    for key in upserts:
        table, values = key.split(":", 1)
        if table == "award_revision":
            continue
        if table not in KEYS or json.loads(values)[0] not in SEASONS:
            raise RuntimeError("Unexpected write outside historical seasons")
    for key in deletes:
        table, values = key.split(":", 1)
        fields = json.loads(values)
        if table != "player_seasons" or fields[0] not in SEASONS or not fields[1].startswith(ARCHIVE_PREFIX):
            raise RuntimeError("Unexpected deletion")
    # Match the YDB backend's transaction limit before making a backup.
    if sum(len(k.encode()) + len(v.encode()) for k,v in upserts.items()) > 4*1024**2 - 1024:
        raise ValueError("Historical import exceeds one safe YDB transaction")
    return upserts, deletes


def private_path(path):
    path = Path(path).resolve()
    if path == ROOT or path.is_relative_to(ROOT):
        raise ValueError("Keep identity mapping and backup outside the repository")
    return path


def private_json(path, data):
    path = private_path(path)
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")


def backup_snapshot(path, schema, rows):
    path = private_path(path)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        db = materialize(schema, rows)
        try:
            with sqlite3.connect(path) as copy:
                db.backup(copy)
                if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError("Backup integrity check failed")
        finally:
            db.close()
    except Exception:
        path.unlink(missing_ok=True)
        raise


def run(backend, schema, history, mapping=None, *, apply=False, expected=None, backup=None, target="local-test"):
    revision, original = backend.snapshot()
    if not revision:
        raise RuntimeError("YDB is not initialized; import cannot initialize it")
    db = materialize(schema, original)
    try:
        if mapping is None:
            if apply:
                raise ValueError("Explicit mapping required")
            return mapping_template(db, history)
        with db:
            summary, approval = stage(db, history, mapping)
        approval = digest([target, approval])
        projected = records(db)
        upserts, deletes = delta(original, projected)
    finally:
        db.close()
    report = dict(summary, plan_sha256=approval, upserts=len(upserts), deletes=len(deletes),
                  projected_rows=len(projected), projected_bytes=sum(len(k.encode()) + len(v.encode()) for k,v in projected.items()),
                  delta_bytes=sum(len(k.encode()) + len(v.encode()) for k,v in upserts.items()), applied=False)
    if apply:
        if expected != approval or backup is None:
            raise ValueError("Apply requires the reviewed plan SHA-256 and a new backup path")
        if upserts or deletes:
            backup_snapshot(backup, schema, original)
            try:
                backend.commit(revision, upserts, deletes, catalog=catalog_size(projected))
            except Conflict as exc:
                raise RuntimeError("YDB changed concurrently; no import committed. Replan and use a new backup path.") from exc
            report["applied"] = True
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iam-stdin", action="store_true", help="Read a temporary IAM token from stdin")
    parser.add_argument("--history", type=Path, default=ROOT / "site/assets/history")
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--prepare", type=Path, metavar="PRIVATE_MAPPING_JSON")
    operation.add_argument("--mapping", type=Path, metavar="PRIVATE_MAPPING_JSON")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--expect-plan")
    parser.add_argument("--backup", type=Path)
    args = parser.parse_args()
    if args.prepare and (args.apply or args.expect_plan or args.backup):
        parser.error("--prepare is read-only")
    if args.apply and (not args.expect_plan or args.backup is None):
        parser.error("--apply requires --expect-plan and --backup")
    if not args.apply and (args.expect_plan or args.backup):
        parser.error("--expect-plan and --backup are only for --apply")
    if args.prepare:
        private_path(args.prepare)
    if args.backup:
        private_path(args.backup)
    mapping = json.loads(private_path(args.mapping).read_text(encoding="utf-8-sig")) if args.mapping else None
    history = load_history(args.history)
    from .ydb_store import YdbRecords
    import ydb.iam
    keyfile = os.getenv("YDB_SERVICE_ACCOUNT_KEY_FILE_CREDENTIALS")
    if args.iam_stdin:
        token = sys.stdin.readline().strip()
        if not token:
            parser.error("Missing IAM token")
        credentials = ydb.AccessTokenCredentials(token)
    else:
        credentials = ydb.iam.ServiceAccountCredentials.from_file(keyfile) if keyfile else None
    backend = YdbRecords(credentials=credentials)
    with tempfile.TemporaryDirectory() as tmp:
        schema = template(Local(Path(tmp)))
        result = run(backend, schema, history, mapping, apply=args.apply,
                     expected=args.expect_plan, backup=args.backup,
                     target=[os.environ["YDB_ENDPOINT"], os.environ["YDB_DATABASE"]])
    if args.prepare:
        private_json(args.prepare, result)
        print("Created private review template; no database changes.")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
