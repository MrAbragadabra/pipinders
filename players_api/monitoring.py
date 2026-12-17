"""Low-cardinality operational metrics; no player identities, request bodies or tokens."""
import os
import time
from collections import defaultdict
from threading import Lock


class Metrics:
    def __init__(self):
        self.lock = Lock()
        self.requests = defaultdict(int)
        self.seconds = defaultdict(float)

    def observe(self, path, status, elapsed):
        group = ("bridge" if path.startswith("/v1/bridge/") else
                 "admin" if path.startswith("/v1/admin") else
                 "media" if path.startswith(("/v1/photos", "/v1/upload")) else
                 "auth" if path in ("/v1/login", "/v1/logout") else
                 "public" if path.startswith("/v1/") else "other")
        status_class = str(status // 100) + "xx"
        with self.lock:
            self.requests[group, status_class] += 1
            self.seconds[group] += elapsed

    def render(self, store):
        with store.db() as db:
            beat = db.execute("SELECT at FROM heartbeat WHERE id=1").fetchone()
            counts = dict(db.execute("SELECT state,count(*) FROM photos GROUP BY state"))
            storage = db.execute("SELECT coalesce(sum(stored_bytes),0) FROM photos").fetchone()[0]
            usage = db.execute("SELECT coalesce(sum(size),0) FROM photos WHERE state IN ('ready','pending','processing')").fetchone()[0]
            profiles = db.execute("SELECT count(*) FROM player_seasons WHERE season=?", (store.season,)).fetchone()[0]
            settings = db.execute("SELECT social,uploads FROM settings WHERE id=1").fetchone()
        db_size = sum(os.path.getsize(str(store.path) + suffix) for suffix in ("", "-wal")
                      if os.path.isfile(str(store.path) + suffix))
        lines = [
            "# TYPE pipinders_social_up gauge", "pipinders_social_up 1",
            "# TYPE pipinders_social_snapshot_age_seconds gauge",
            f"pipinders_social_snapshot_age_seconds {max(0,time.time()-beat[0]) if beat else -1}",
            f"pipinders_social_quota_used_bytes {usage}",
            f"pipinders_social_storage_limit_bytes {int(os.getenv('PROFILE_STORAGE_BYTES','1073741824'))}",
            "# TYPE pipinders_social_profiles gauge", f"pipinders_social_profiles {profiles}",
            "# TYPE pipinders_social_storage_known_bytes gauge", f"pipinders_social_storage_known_bytes {storage}",
            "# TYPE pipinders_social_db_bytes gauge", f"pipinders_social_db_bytes {db_size}",
            "# TYPE pipinders_social_enabled gauge", f"pipinders_social_enabled {settings[0]}",
            "# TYPE pipinders_social_uploads_enabled gauge", f"pipinders_social_uploads_enabled {settings[1]}",
            "# TYPE pipinders_social_photos gauge",
        ]
        lines.extend(f'pipinders_social_photos{{state="{state}"}} {counts.get(state,0)}'
                     for state in ("ready","pending","quarantined","deleting"))
        with self.lock:
            lines.append("# TYPE pipinders_social_requests_total counter")
            lines.extend(f'pipinders_social_requests_total{{group="{group}",status="{status}"}} {count}'
                         for (group,status),count in sorted(self.requests.items()))
            lines.append("# TYPE pipinders_social_request_seconds_total counter")
            lines.extend(f'pipinders_social_request_seconds_total{{group="{group}"}} {elapsed:.6f}'
                         for group,elapsed in sorted(self.seconds.items()))
        return "\n".join(lines)+"\n"
