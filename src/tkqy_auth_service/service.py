from __future__ import annotations

from typing import Any

from .storage import JsonFileStore


def _success(data: Any = None, msg: str = "success") -> dict[str, Any]:
    return {"code": 200, "msg": msg, "data": data}


def _error(code: int, msg: str, data: Any = None) -> dict[str, Any]:
    return {"code": code, "msg": msg, "data": data if data is not None else {}}


def _device_payload(device_no: str | None) -> dict[str, str]:
    normalized = device_no or "device-unknown"
    return {"device_no": normalized, "deviceNo": normalized}


class AuthService:
    def __init__(self, store: JsonFileStore):
        self.store = store

    def _extract_device_no(self, payload: dict[str, Any]) -> str | None:
        return payload.get("device_no") or payload.get("deviceNo")

    def _require_fields(self, payload: dict[str, Any], *names: str) -> str | None:
        for name in names:
            value = payload.get(name)
            if value is None or str(value).strip() == "":
                return name
        return None

    def _account_response(self, account_id: str, token: str | None = None) -> dict[str, Any]:
        account = self.store.get_account(account_id)
        if not account:
            return _error(404, "账号不存在")
        access_token = token or self.store.create_session(account_id)
        data = {
            "account": account["account"],
            "username": account["username"],
            "jwt_token": access_token,
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": 86400,
            "agent": account["agent"],
            "authSoftList": account["authSoftList"],
            "openTimes": account["openTimes"],
        }
        return _success(data)

    def get_login_qr_data(self, payload: dict[str, Any]) -> dict[str, Any]:
        device_no = self._extract_device_no(payload)
        if not device_no:
            return _error(400, "缺少设备编号", _device_payload(device_no))
        session_id = self.store.create_qr_session(device_no)
        svg = (
            "data:image/svg+xml;utf8,"
            f"<svg xmlns='http://www.w3.org/2000/svg' width='180' height='180'>"
            f"<rect width='180' height='180' fill='white'/>"
            f"<text x='10' y='90' font-size='12'>QR:{session_id}</text></svg>"
        )
        return _success(svg)

    def login(self, payload: dict[str, Any]) -> dict[str, Any]:
        missing = self._require_fields(payload, "username", "password")
        if missing:
            return _error(400, f"缺少参数:{missing}")
        account = self.store.get_account_by_username(str(payload.get("username", "")))
        if not account or account["password"] != payload.get("password"):
            return _error(405, "账号或密码错误")
        device_no = self._extract_device_no(payload)
        if device_no:
            self.store.set_device_status(device_no, "active", str(account["id"]))
        token = self.store.create_session(str(account["id"]), device_no=device_no)
        return _success({"jwt_token": token, "access_token": token, "token_type": "Bearer", "expires_in": 86400})

    def check(self, payload: dict[str, Any]) -> dict[str, Any]:
        missing = self._require_fields(payload, "session_id")
        if missing:
            return _error(400, f"缺少参数:{missing}")
        session = self.store.get_qr_session(str(payload.get("session_id", "")))
        if not session:
            return _error(404, "二维码会话不存在")
        if not session.get("authorized"):
            return _error(401, "等待扫码登录")
        return self._account_response(str(session["account_id"]))

    def info(self, payload: dict[str, Any], token: str | None = None) -> dict[str, Any]:
        session = self.store.get_session(token)
        device_no = self._extract_device_no(payload)
        if token and not session:
            return _error(401, "登录已失效", _device_payload(device_no))
        if session:
            return self._account_response(str(session["account_id"]), token=token)

        device = self.store.get_device(device_no) if device_no else None
        if not device:
            return _error(404, "设备未激活", _device_payload(device_no))

        status = device.get("status")
        if status == "active":
            return self._account_response(str(device["account_id"]))
        if status == "expired":
            return _error(401, "设备已过期", _device_payload(device_no))
        if status == "disabled":
            return _error(403, "设备已被禁用", _device_payload(device_no))
        if status == "invalid":
            return _error(400, "设备状态异常", _device_payload(device_no))
        if status == "error":
            return _error(405, "授权异常", _device_payload(device_no))
        return _error(404, "设备未激活", _device_payload(device_no))

    def activate(self, payload: dict[str, Any]) -> dict[str, Any]:
        device_no = self._extract_device_no(payload)
        if not device_no:
            return _error(400, "缺少参数:device_no", _device_payload(device_no))
        missing = self._require_fields(payload, "inviteCode")
        if missing:
            return _error(400, f"缺少参数:{missing}", _device_payload(device_no))
        consumed = self.store.consume_invite_code(str(payload["inviteCode"]), device_no)
        if not consumed:
            return _error(405, "邀请码无效", _device_payload(device_no))
        self.store.set_device_status(str(device_no), "active")
        return _success(_device_payload(device_no), "激活成功")

    def reset_password(self, payload: dict[str, Any]) -> dict[str, Any]:
        account = self.store.get_account("account-primary")
        data = {"username": account["username"], "password": account["password"]}
        return _success(data, f"账号:{account['username']}，密码:{account['password']}")

    def get_open_times(self, payload: dict[str, Any]) -> dict[str, Any]:
        account = self.store.get_account("account-primary")
        return _success(account["openTimes"])

    def exchange(self, payload: dict[str, Any]) -> dict[str, Any]:
        device_no = self._extract_device_no(payload)
        if not device_no:
            return _error(400, "缺少参数:device_no", _device_payload(device_no))
        missing = self._require_fields(payload, "redeemCode")
        if missing:
            return _error(400, f"缺少参数:{missing}", _device_payload(device_no))
        consumed = self.store.consume_redeem_code(str(payload["redeemCode"]), device_no)
        if not consumed:
            return _error(405, "卡密无效", _device_payload(device_no))
        self.store.set_device_status(str(device_no), "active")
        return _success(_device_payload(device_no), "兑换成功")

    def logout(self, payload: dict[str, Any], token: str | None = None) -> dict[str, Any]:
        self.store.invalidate_session(token)
        return _success({}, "退出成功")

    def version(self, payload: dict[str, Any]) -> dict[str, Any]:
        return _success(self.store.get_version())

    def update_password(self, payload: dict[str, Any]) -> dict[str, Any]:
        missing = self._require_fields(payload, "username", "oldPassword", "newPassword", "newPassword1")
        if missing:
            return _error(400, f"缺少参数:{missing}")
        username = str(payload["username"])
        account = self.store.get_account_by_username(username)
        if not account or account["password"] != payload.get("oldPassword"):
            return _error(405, "旧密码错误")
        if payload.get("newPassword") != payload.get("newPassword1"):
            return _error(405, "两次密码输入不一致")
        self.store.update_password(username, str(payload["newPassword"]))
        return _success({}, "密码修改成功")
