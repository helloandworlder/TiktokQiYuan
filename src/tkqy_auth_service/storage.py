from __future__ import annotations

import json
import uuid
from pathlib import Path


def _default_state() -> dict[str, object]:
    return {
        "version": {
            "version": "26.4.6",
            "minVersion": "26.4.6",
            "downloadUrl": "http://127.0.0.1:34781/downloads/tkqy-auth-service",
            "forceUpdate": False,
        },
        "accounts": {
            "account-primary": {
                "id": "account-primary",
                "account": "demo-user",
                "username": "demo-user",
                "password": "demo-pass",
                "agent": {"notice": "local auth service", "contactImageUrl": ""},
                "authSoftList": [
                    {
                        "softTypeName": "TK起源",
                        "accountNumber": "1",
                        "expiredDate": "2099-12-31",
                    }
                ],
                "openTimes": {"openTimes": 999},
            }
        },
        "devices": {},
        "sessions": {},
        "qr_sessions": [],
        "invite_codes": {"INVITE-100": {"active": True, "device_no": None}},
        "redeem_codes": {"REDEEM-100": {"active": True, "device_no": None}},
    }


class JsonFileStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write(_default_state())

    def _read(self) -> dict[str, object]:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, payload: dict[str, object]) -> None:
        self.path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def get_account_by_username(self, username: str) -> dict[str, object] | None:
        for account in self._read()["accounts"].values():
            if account["username"] == username:
                return account
        return None

    def get_account(self, account_id: str) -> dict[str, object] | None:
        return self._read()["accounts"].get(account_id)

    def get_device(self, device_no: str | None) -> dict[str, object] | None:
        if not device_no:
            return None
        return self._read()["devices"].get(device_no)

    def upsert_device(self, device: dict[str, object]) -> None:
        payload = self._read()
        current = payload["devices"].get(device["device_no"], {})
        current.update(device)
        payload["devices"][device["device_no"]] = current
        self._write(payload)

    def set_device_status(self, device_no: str, status: str, account_id: str = "account-primary") -> None:
        self.upsert_device({"device_no": device_no, "status": status, "account_id": account_id})

    def create_session(self, account_id: str, device_no: str | None = None) -> str:
        payload = self._read()
        token = uuid.uuid4().hex
        payload["sessions"][token] = {
            "token": token,
            "account_id": account_id,
            "device_no": device_no,
            "active": True,
        }
        self._write(payload)
        return token

    def get_session(self, token: str | None) -> dict[str, object] | None:
        if not token:
            return None
        session = self._read()["sessions"].get(token)
        if session and session.get("active"):
            return session
        return None

    def invalidate_session(self, token: str | None) -> None:
        if not token:
            return
        payload = self._read()
        session = payload["sessions"].get(token)
        if session:
            session["active"] = False
            self._write(payload)

    def create_qr_session(self, device_no: str | None = None, account_id: str = "account-primary") -> str:
        payload = self._read()
        session_id = uuid.uuid4().hex
        payload["qr_sessions"].append(
            {
                "session_id": session_id,
                "device_no": device_no,
                "account_id": account_id,
                "authorized": False,
            }
        )
        self._write(payload)
        return session_id

    def get_qr_session(self, session_id: str | None) -> dict[str, object] | None:
        if not session_id:
            return None
        for session in self._read()["qr_sessions"]:
            if session["session_id"] == session_id:
                return session
        return None

    def get_latest_qr_session(self) -> dict[str, object] | None:
        sessions = self._read()["qr_sessions"]
        return sessions[-1] if sessions else None

    def authorize_qr_session(self, session_id: str, account_id: str) -> None:
        payload = self._read()
        for session in payload["qr_sessions"]:
            if session["session_id"] == session_id:
                session["authorized"] = True
                session["account_id"] = account_id
                break
        self._write(payload)

    def _consume_code(self, key: str, code: str, device_no: str) -> bool:
        payload = self._read()
        entry = payload[key].get(code)
        if not entry or not entry.get("active"):
            return False
        bound_device = entry.get("device_no")
        if bound_device and bound_device != device_no:
            return False
        entry["active"] = False
        entry["device_no"] = device_no
        self._write(payload)
        return True

    def consume_invite_code(self, code: str, device_no: str) -> bool:
        return self._consume_code("invite_codes", code, device_no)

    def consume_redeem_code(self, code: str, device_no: str) -> bool:
        return self._consume_code("redeem_codes", code, device_no)

    def update_password(self, username: str, new_password: str) -> None:
        payload = self._read()
        for account in payload["accounts"].values():
            if account["username"] == username:
                account["password"] = new_password
                break
        self._write(payload)

    def get_version(self) -> dict[str, object]:
        return dict(self._read()["version"])
