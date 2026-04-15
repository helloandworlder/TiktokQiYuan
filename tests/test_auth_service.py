import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tkqy_auth_service.app import create_app
from tkqy_auth_service.service import AuthService
from tkqy_auth_service.storage import JsonFileStore
from tkqy_recover.remote_auth import rewrite_remote_auth_config


class RewriteRemoteAuthConfigTests(unittest.TestCase):
    def test_rewrites_default_remote_base_and_all_lines(self):
        source = """
const fr={remoteHttpBaseUrl:"https://api.sphkits.com/api",remoteHttpBaseUrlList:[
{id:"line1",path:"https://api.smdbs.com/api",label:"线路1"},
{id:"line0",path:"https://api.sphkits.com/api",label:"线路2"},
{id:"line2",path:"https://jkjz.mallbei.com/api",label:"线路3"}],client_code:"tkqy"};
"""

        rewritten = rewrite_remote_auth_config(source, "http://127.0.0.1:34781/api")

        self.assertIn('remoteHttpBaseUrl:"http://127.0.0.1:34781/api"', rewritten)
        self.assertNotIn("https://api.smdbs.com/api", rewritten)
        self.assertNotIn("https://api.sphkits.com/api", rewritten)
        self.assertNotIn("https://jkjz.mallbei.com/api", rewritten)
        self.assertEqual(rewritten.count("http://127.0.0.1:34781/api"), 4)


class AuthServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.data_path = Path(self.temp_dir.name) / "auth-data.json"
        self.store = JsonFileStore(self.data_path)
        self.service = AuthService(self.store)

    def test_info_returns_not_activated_for_unknown_device(self):
        payload = self.service.info({"device_no": "device-new"})

        self.assertEqual(payload["code"], 404)
        self.assertEqual(payload["data"]["device_no"], "device-new")

    def test_activate_then_info_returns_authorized_account_payload(self):
        first = self.service.info({"device_no": "device-activate"})
        self.assertEqual(first["code"], 404)

        activated = self.service.activate({"device_no": "device-activate", "inviteCode": "INVITE-100"})
        self.assertEqual(activated["code"], 200)

        second = self.service.info({"device_no": "device-activate"})
        self.assertEqual(second["code"], 200)
        self.assertIn("access_token", second["data"])
        self.assertIn("agent", second["data"])
        self.assertIn("authSoftList", second["data"])

    def test_exchange_turns_expired_device_back_to_active(self):
        self.store.upsert_device({"device_no": "device-expired", "status": "expired", "account_id": "account-primary"})

        before = self.service.info({"device_no": "device-expired"})
        self.assertEqual(before["code"], 401)

        exchanged = self.service.exchange({"device_no": "device-expired", "redeemCode": "REDEEM-100"})
        self.assertEqual(exchanged["code"], 200)

        after = self.service.info({"device_no": "device-expired"})
        self.assertEqual(after["code"], 200)

    def test_login_info_and_logout_share_session_state(self):
        logged_in = self.service.login(
            {
                "username": "demo-user",
                "password": "demo-pass",
                "login_type": 3,
                "remoteHttpBaseUrl": "http://127.0.0.1:34781/api",
            }
        )
        self.assertEqual(logged_in["code"], 200)
        token = logged_in["data"]["jwt_token"]

        info = self.service.info({"device_no": "device-login"}, token=token)
        self.assertEqual(info["code"], 200)
        self.assertEqual(info["data"]["account"], "demo-user")

        logged_out = self.service.logout({}, token=token)
        self.assertEqual(logged_out["code"], 200)

        after = self.service.info({"device_no": "device-login"}, token=token)
        self.assertEqual(after["code"], 401)

    def test_qrcode_flow_check_waits_until_qr_session_is_authorized(self):
        qr = self.service.get_login_qr_data({"device_no": "device-qr"})
        self.assertEqual(qr["code"], 200)
        self.assertTrue(str(qr["data"]).startswith("data:image/svg+xml;utf8,"))
        session_id = self.store.get_latest_qr_session()["session_id"]

        waiting = self.service.check({"session_id": session_id})
        self.assertEqual(waiting["code"], 401)

        self.store.authorize_qr_session(session_id, "account-primary")
        ready = self.service.check({"session_id": session_id})
        self.assertEqual(ready["code"], 200)
        self.assertEqual(ready["data"]["account"], "demo-user")

    def test_strict_activate_exchange_and_login_require_valid_inputs(self):
        activate_missing = self.service.activate({"device_no": "device-missing"})
        self.assertEqual(activate_missing["code"], 400)

        exchange_missing = self.service.exchange({"device_no": "device-missing"})
        self.assertEqual(exchange_missing["code"], 400)

        login_missing = self.service.login({"username": "", "password": ""})
        self.assertEqual(login_missing["code"], 400)

    def test_codes_are_single_use_and_bound_device_remains_consistent(self):
        activated = self.service.activate({"device_no": "device-one", "inviteCode": "INVITE-100"})
        self.assertEqual(activated["code"], 200)

        reused = self.service.activate({"device_no": "device-two", "inviteCode": "INVITE-100"})
        self.assertEqual(reused["code"], 405)

        self.store.upsert_device({"device_no": "device-expired", "status": "expired", "account_id": "account-primary"})
        exchanged = self.service.exchange({"device_no": "device-expired", "redeemCode": "REDEEM-100"})
        self.assertEqual(exchanged["code"], 200)

        exchange_reused = self.service.exchange({"device_no": "device-other", "redeemCode": "REDEEM-100"})
        self.assertEqual(exchange_reused["code"], 405)

    def test_reset_password_update_password_open_times_and_version_are_compatible(self):
        reset_payload = self.service.reset_password({"remoteHttpBaseUrl": "http://127.0.0.1:34781/api"})
        self.assertEqual(reset_payload["code"], 200)
        self.assertIn("账号:", reset_payload["msg"])
        self.assertIn("密码:", reset_payload["msg"])
        original_password = reset_payload["data"]["password"]

        updated = self.service.update_password(
            {
                "username": reset_payload["data"]["username"],
                "oldPassword": original_password,
                "newPassword": "changed-pass",
                "newPassword1": "changed-pass",
            }
        )
        self.assertEqual(updated["code"], 200)

        open_times = self.service.get_open_times({"device_no": "device-open-times"})
        self.assertEqual(open_times["code"], 200)
        self.assertIn("openTimes", open_times["data"])

        version = self.service.version({})
        self.assertEqual(version["code"], 200)
        self.assertIn("version", version["data"])
        self.assertIn("minVersion", version["data"])
        self.assertIn("downloadUrl", version["data"])


class FastApiAppTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        store = JsonFileStore(Path(self.temp_dir.name) / "auth-data.json")
        self.app = create_app(AuthService(store))
        self.client = TestClient(self.app)

    def test_create_app_returns_fastapi_app(self):
        self.assertIsInstance(self.app, FastAPI)

    def test_fastapi_app_serves_account_version(self):
        response = self.client.get("/api/account/version")
        payload = response.json()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["code"], 200)
        self.assertIn("version", payload["data"])

    def test_fastapi_app_parses_form_payload_for_password_update(self):
        reset_payload = self.client.get("/api/account/reset_password").json()
        response = self.client.post(
            "/api/td-user/update-password",
            data={
                "username": reset_payload["data"]["username"],
                "oldPassword": reset_payload["data"]["password"],
                "newPassword": "fresh-pass",
                "newPassword1": "fresh-pass",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["code"], 200)


if __name__ == "__main__":
    unittest.main()
