from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import difflib
import json
from pathlib import Path


@dataclass(frozen=True)
class AccessPolicyVersionRecord:
    version_id: str
    policy_version: str
    previous_policy_version: str | None
    actor_user_id: str | None
    change_comment: str | None
    created_at: str
    snapshot_path: str


class AccessPolicyStore:
    def __init__(self, *, policy_path: Path, versions_dir: Path) -> None:
        self.policy_path = policy_path
        self.versions_dir = versions_dir
        self.policy_path.parent.mkdir(parents=True, exist_ok=True)
        self.versions_dir.mkdir(parents=True, exist_ok=True)

    def read_current_payload(self) -> dict[str, object]:
        return json.loads(self.policy_path.read_text(encoding="utf-8"))

    def list_versions(self) -> list[AccessPolicyVersionRecord]:
        records: list[AccessPolicyVersionRecord] = []
        for manifest_path in sorted(self.versions_dir.glob("*.manifest.json"), reverse=True):
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            records.append(
                AccessPolicyVersionRecord(
                    version_id=str(payload["version_id"]),
                    policy_version=str(payload["policy_version"]),
                    previous_policy_version=(
                        str(payload["previous_policy_version"])
                        if payload.get("previous_policy_version")
                        else None
                    ),
                    actor_user_id=(
                        str(payload["actor_user_id"])
                        if payload.get("actor_user_id")
                        else None
                    ),
                    change_comment=(
                        str(payload["change_comment"])
                        if payload.get("change_comment")
                        else None
                    ),
                    created_at=str(payload["created_at"]),
                    snapshot_path=str(payload["snapshot_path"]),
                )
            )
        return records

    def get_version(self, version_id: str) -> AccessPolicyVersionRecord | None:
        manifest_path = self.versions_dir / f"{version_id}.manifest.json"
        if not manifest_path.exists():
            return None
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        return AccessPolicyVersionRecord(
            version_id=str(payload["version_id"]),
            policy_version=str(payload["policy_version"]),
            previous_policy_version=(
                str(payload["previous_policy_version"])
                if payload.get("previous_policy_version")
                else None
            ),
            actor_user_id=(
                str(payload["actor_user_id"])
                if payload.get("actor_user_id")
                else None
            ),
            change_comment=(
                str(payload["change_comment"])
                if payload.get("change_comment")
                else None
            ),
            created_at=str(payload["created_at"]),
            snapshot_path=str(payload["snapshot_path"]),
        )

    def load_snapshot_payload(self, version_id: str) -> dict[str, object] | None:
        record = self.get_version(version_id)
        if record is None:
            return None
        snapshot_path = Path(record.snapshot_path)
        if not snapshot_path.exists():
            return None
        return json.loads(snapshot_path.read_text(encoding="utf-8"))

    def diff_versions(self, *, from_version_id: str, to_version_id: str) -> dict[str, object] | None:
        from_record = self.get_version(from_version_id)
        to_record = self.get_version(to_version_id)
        if from_record is None or to_record is None:
            return None

        from_payload = self.load_snapshot_payload(from_version_id)
        to_payload = self.load_snapshot_payload(to_version_id)
        if from_payload is None or to_payload is None:
            return None

        from_text = json.dumps(from_payload, ensure_ascii=False, indent=2).splitlines()
        to_text = json.dumps(to_payload, ensure_ascii=False, indent=2).splitlines()
        diff_lines = list(
            difflib.unified_diff(
                from_text,
                to_text,
                fromfile=f"{from_version_id}:{from_record.policy_version}",
                tofile=f"{to_version_id}:{to_record.policy_version}",
                lineterm="",
            )
        )
        return {
            "from_version_id": from_version_id,
            "to_version_id": to_version_id,
            "from_policy_version": from_record.policy_version,
            "to_policy_version": to_record.policy_version,
            "diff_lines": diff_lines,
            "changed": bool(diff_lines),
        }

    def apply_policy(
        self,
        *,
        new_payload: dict[str, object],
        actor_user_id: str | None,
        change_comment: str | None,
    ) -> AccessPolicyVersionRecord:
        current_payload = self.read_current_payload()
        previous_policy_version = (
            str(current_payload.get("version"))
            if current_payload.get("version") is not None
            else None
        )
        policy_version = (
            str(new_payload.get("version"))
            if new_payload.get("version") is not None
            else "unknown"
        )
        version_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        snapshot_path = self.versions_dir / f"{version_id}.policy.json"
        manifest_path = self.versions_dir / f"{version_id}.manifest.json"

        snapshot_path.write_text(
            json.dumps(new_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        self.policy_path.write_text(
            json.dumps(new_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        record = AccessPolicyVersionRecord(
            version_id=version_id,
            policy_version=policy_version,
            previous_policy_version=previous_policy_version,
            actor_user_id=actor_user_id,
            change_comment=change_comment,
            created_at=datetime.now(timezone.utc).isoformat(),
            snapshot_path=str(snapshot_path),
        )
        manifest_path.write_text(
            json.dumps(
                {
                    "version_id": record.version_id,
                    "policy_version": record.policy_version,
                    "previous_policy_version": record.previous_policy_version,
                    "actor_user_id": record.actor_user_id,
                    "change_comment": record.change_comment,
                    "created_at": record.created_at,
                    "snapshot_path": record.snapshot_path,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        return record

    def rollback_to_version(
        self,
        *,
        version_id: str,
        actor_user_id: str | None,
        change_comment: str | None,
    ) -> tuple[AccessPolicyVersionRecord, str] | None:
        snapshot_payload = self.load_snapshot_payload(version_id)
        if snapshot_payload is None:
            return None
        restored_from = version_id
        record = self.apply_policy(
            new_payload=snapshot_payload,
            actor_user_id=actor_user_id,
            change_comment=change_comment,
        )
        return record, restored_from
