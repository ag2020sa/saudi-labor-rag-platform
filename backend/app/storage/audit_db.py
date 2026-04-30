from __future__ import annotations

from pathlib import Path
import json
import sqlite3
from collections import Counter


class AuditDB:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_events (
                    audit_event_id TEXT PRIMARY KEY,
                    query_text TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    status TEXT NOT NULL,
                    latency_ms INTEGER NOT NULL,
                    retrieved_chunks TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                )
                """
            )
            columns = {
                row[1]
                for row in conn.execute("PRAGMA table_info(audit_events)").fetchall()
            }
            if "metadata_json" not in columns:
                conn.execute(
                    "ALTER TABLE audit_events ADD COLUMN metadata_json TEXT NOT NULL DEFAULT '{}'"
                )
            conn.commit()

    def log_event(
        self,
        *,
        audit_event_id: str,
        query_text: str,
        provider: str,
        status: str,
        latency_ms: int,
        retrieved_chunks: list[dict[str, str | float]],
        metadata: dict[str, object] | None = None,
    ) -> None:
        with sqlite3.connect(self.path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO audit_events (
                    audit_event_id, query_text, provider, status, latency_ms, retrieved_chunks, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    audit_event_id,
                    query_text,
                    provider,
                    status,
                    latency_ms,
                    json.dumps(retrieved_chunks, ensure_ascii=False),
                    json.dumps(metadata or {}, ensure_ascii=False),
                ),
            )
            conn.commit()

    def _row_to_payload(self, row: tuple[object, ...]) -> dict[str, object]:
        return {
            "audit_event_id": str(row[0]),
            "query_text": str(row[1]),
            "provider": str(row[2]),
            "status": str(row[3]),
            "latency_ms": int(row[4]),
            "retrieved_chunks": json.loads(str(row[5])),
            "metadata": json.loads(str(row[6])) if row[6] else {},
        }

    def _matches_filters(
        self,
        item: dict[str, object],
        *,
        status: str | None,
        access_decision: str | None,
        source_scope: str | None,
        actor_user_id: str | None,
        query_text: str | None,
    ) -> bool:
        metadata = item.get("metadata", {})
        metadata_dict = metadata if isinstance(metadata, dict) else {}
        item_status = str(item.get("status", ""))
        item_query_text = str(item.get("query_text", ""))
        item_access_decision = str(metadata_dict.get("access_decision", ""))
        item_source_scope = str(metadata_dict.get("source_scope", ""))
        item_actor_user_id = str(metadata_dict.get("actor_user_id", ""))

        if status and item_status != status:
            return False
        if access_decision and item_access_decision != access_decision:
            return False
        if source_scope and item_source_scope != source_scope:
            return False
        if actor_user_id and item_actor_user_id != actor_user_id:
            return False
        if query_text and query_text.casefold() not in item_query_text.casefold():
            return False
        return True

    def fetch_recent_events(
        self,
        *,
        limit: int = 20,
        status: str | None = None,
        access_decision: str | None = None,
        source_scope: str | None = None,
        actor_user_id: str | None = None,
        query_text: str | None = None,
    ) -> list[dict[str, object]]:
        with sqlite3.connect(self.path) as conn:
            rows = conn.execute(
                """
                SELECT audit_event_id, query_text, provider, status, latency_ms, retrieved_chunks, metadata_json
                FROM audit_events
                ORDER BY rowid DESC
                """,
            ).fetchall()
        events = [self._row_to_payload(row) for row in rows]
        filtered_events = [
            item
            for item in events
            if self._matches_filters(
                item,
                status=status,
                access_decision=access_decision,
                source_scope=source_scope,
                actor_user_id=actor_user_id,
                query_text=query_text,
            )
        ]
        return filtered_events[:limit]

    def fetch_event(self, audit_event_id: str) -> dict[str, object] | None:
        with sqlite3.connect(self.path) as conn:
            row = conn.execute(
                """
                SELECT audit_event_id, query_text, provider, status, latency_ms, retrieved_chunks, metadata_json
                FROM audit_events
                WHERE audit_event_id = ?
                """,
                (audit_event_id,),
            ).fetchone()
        return self._row_to_payload(row) if row else None

    def fetch_observability_summary(self) -> dict[str, object]:
        with sqlite3.connect(self.path) as conn:
            rows = conn.execute(
                """
                SELECT audit_event_id, query_text, provider, status, latency_ms, retrieved_chunks, metadata_json
                FROM audit_events
                """
            ).fetchall()

        events = [self._row_to_payload(row) for row in rows]
        status_counter: Counter[str] = Counter()
        provider_counter: Counter[str] = Counter()
        access_reason_counter: Counter[str] = Counter()
        source_scope_counter: Counter[str] = Counter()
        tenant_counter: Counter[str] = Counter()
        project_counter: Counter[str] = Counter()
        total_latency = 0

        for item in events:
            status = str(item["status"])
            provider = str(item["provider"])
            metadata = item.get("metadata", {})
            metadata_dict = metadata if isinstance(metadata, dict) else {}

            status_counter[status] += 1
            provider_counter[provider] += 1
            total_latency += int(item["latency_ms"])

            access_reason = metadata_dict.get("access_reason")
            source_scope = metadata_dict.get("source_scope")
            actor_tenant_id = metadata_dict.get("actor_tenant_id")
            actor_project_id = metadata_dict.get("actor_project_id")

            if access_reason:
                access_reason_counter[str(access_reason)] += 1
            if source_scope:
                source_scope_counter[str(source_scope)] += 1
            if actor_tenant_id:
                tenant_counter[str(actor_tenant_id)] += 1
            if actor_project_id:
                project_counter[str(actor_project_id)] += 1

        def _top(counter: Counter[str]) -> list[dict[str, object]]:
            return [
                {"key": key, "count": count}
                for key, count in counter.most_common(10)
            ]

        total_events = len(events)
        return {
            "total_events": total_events,
            "status_counts": _top(status_counter),
            "provider_counts": _top(provider_counter),
            "access_reason_counts": _top(access_reason_counter),
            "source_scope_counts": _top(source_scope_counter),
            "tenant_counts": _top(tenant_counter),
            "project_counts": _top(project_counter),
            "average_latency_ms": (
                round(total_latency / total_events, 2) if total_events else 0.0
            ),
            "denied_events": status_counter.get("denied", 0),
            "blocked_events": status_counter.get("blocked", 0),
            "policy_change_events": status_counter.get("policy_change", 0),
        }
