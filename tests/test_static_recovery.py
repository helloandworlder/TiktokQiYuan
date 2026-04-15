import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import json

from tkqy_recover.analysis import scan_extracted_root, summarize_pyinstaller_entries
from tkqy_recover.api_scan import scan_api_surface
from tkqy_recover.auth_logic import extract_auth_logic
from tkqy_recover.cli import main
from tkqy_recover.pipeline import run_static_recovery
from tkqy_recover.workflow import recover_bundle
from tkqy_recover.reporting import render_markdown_report


class ScanExtractedRootTests(unittest.TestCase):
    def test_detects_electron_bundle_and_service_executables(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            (root / 'resources').mkdir()
            (root / 'resources' / 'app.asar').write_bytes(b'asar')
            (root / 'service').mkdir()
            (root / 'service' / 'tk_proxy_server.exe').write_bytes(b'')
            (root / 'service' / 'jike.exe').write_bytes(b'')
            (root / 'TK起源.exe').write_bytes(b'')

            report = scan_extracted_root(root)

            self.assertTrue(report.has_electron_bundle)
            self.assertEqual(report.launcher_name, 'TK起源.exe')
            self.assertEqual([item.name for item in report.service_executables], ['jike.exe', 'tk_proxy_server.exe'])
            self.assertEqual(report.app_asar.relative_to(root).as_posix(), 'resources/app.asar')


class SummarizePyInstallerEntriesTests(unittest.TestCase):
    def test_infers_python_and_old_pyarmor_runtime(self):
        entries = [
            'python39.dll',
            'base_library.zip',
            '_pytransform.dll',
            'pytransform',
            'mitmproxy_wireguard\\mitmproxy_wireguard.pyd',
            'pydivert\\windivert_dll\\WinDivert64.sys',
        ]

        summary = summarize_pyinstaller_entries(entries)

        self.assertEqual(summary.python_version, '3.9')
        self.assertEqual(summary.pyarmor_family, 'pytransform')
        self.assertTrue(summary.has_mitmproxy)
        self.assertTrue(summary.has_windivert)


class RenderMarkdownReportTests(unittest.TestCase):
    def test_renders_human_readable_summary(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            (root / 'resources').mkdir()
            (root / 'resources' / 'app.asar').write_bytes(b'asar')
            (root / 'service').mkdir()
            (root / 'service' / 'tk_proxy_server.exe').write_bytes(b'')
            extracted = scan_extracted_root(root)
            pyi = summarize_pyinstaller_entries(['python39.dll', '_pytransform.dll', 'pytransform'])

            markdown = render_markdown_report(extracted, {'tk_proxy_server.exe': pyi})

            self.assertIn('Electron bundle detected', markdown)
            self.assertIn('resources/app.asar', markdown)
            self.assertIn('tk_proxy_server.exe', markdown)
            self.assertIn('PyArmor family: pytransform', markdown)
            self.assertIn('Python: 3.9', markdown)


class RunStaticRecoveryTests(unittest.TestCase):
    def test_writes_json_and_markdown_reports_for_existing_extracted_root(self):
        with TemporaryDirectory() as td:
            root = Path(td) / 'bundle'
            out_dir = Path(td) / 'report'
            (root / 'resources').mkdir(parents=True)
            (root / 'resources' / 'app.asar').write_bytes(b'asar')
            (root / 'service').mkdir()
            (root / 'service' / 'tk_proxy_server.exe').write_bytes(b'')
            (root / 'TK起源.exe').write_bytes(b'')

            result = run_static_recovery(root, out_dir, pyinstaller_entries={'tk_proxy_server.exe': ['python39.dll', '_pytransform.dll']})

            self.assertEqual(result.extracted_root, root.absolute())
            self.assertTrue((out_dir / 'report.json').exists())
            self.assertTrue((out_dir / 'report.md').exists())
            payload = json.loads((out_dir / 'report.json').read_text(encoding='utf-8'))
            self.assertEqual(payload['bundle']['launcher'], 'TK起源.exe')
            self.assertEqual(payload['services']['tk_proxy_server.exe']['pyarmor_family'], 'pytransform')
            self.assertIn('Electron bundle detected', (out_dir / 'report.md').read_text(encoding='utf-8'))


class CliTests(unittest.TestCase):
    def test_analyze_command_uses_existing_extracted_root(self):
        with TemporaryDirectory() as td:
            root = Path(td) / 'bundle'
            out_dir = Path(td) / 'report'
            (root / 'resources').mkdir(parents=True)
            (root / 'resources' / 'app.asar').write_bytes(b'asar')
            (root / 'service').mkdir()
            (root / 'service' / 'tk_proxy_server.exe').write_bytes(b'')

            exit_code = main(['analyze', '--extracted-root', str(root), '--output-root', str(out_dir)])

            self.assertEqual(exit_code, 0)
            self.assertTrue((out_dir / 'report.json').exists())
            self.assertTrue((out_dir / 'report.md').exists())


class ExtractAuthLogicTests(unittest.TestCase):
    def test_extracts_local_license_and_remote_account_endpoints(self):
        ipc_main = """
ipcMain.on('verify-license', event => {
  message = executeCommand('cmd.exe', ['/c', path.join(getMainAppPath(), 'get_expired_check.bat')])
  mainWin.webContents.send('verify-license-message', message)
})
ipcMain.on('get-machine-code', event => {
  message = executeCommand('cmd.exe', ['/c', path.join(getMainAppPath(), 'get_device_fingerprint.bat')])
  mainWin.webContents.send('machine-code-message', message)
})
ipcMain.on('write-license', (event, data) => {
  let filePath = path.join(getMainAppPath(), 'license.lic')
})
"""
        bundle = """
const fr={tenantId:"591237",clientId:"tiktok",clientSecret:"tk_laozhou",baseUrl:"http://127.0.0.1:9802",
remoteHttpBaseUrl:"http://127.0.0.1:34781/api",remoteHttpBaseUrlList:[{id:"line1",path:"http://127.0.0.1:34781/api",label:"线路1"}],client_code:"tkqy"};
const Ff="account",mKe=e=>It.get(Ff+"/get_login_qr_data",e),hKe=e=>It.post(Ff+"/login",e),vKe=e=>It.get(Ff+"/check",e,{notShowErrorMsg:!0}),gKe=e=>It.get(Ff+"/info",e,{notShowErrorMsg:!0}),_Ke=e=>It.get(Ff+"/activate",e),CKe=e=>It.get(Ff+"/exchange",e),Jl={getQRCode:mKe,check:vKe,info:gKe,activate:_Ke,exchange:CKe,login:hKe};
const c={inviteCode:"",redeemCode:""};
const flow=()=>{i.value==404&&Jl.activate(c).then(y=>{y&&y.code==200&&s()}),i.value==401&&Jl.exchange(c).then(y=>{y&&y.code==200&&s()})}
"""

        report = extract_auth_logic(ipc_main, bundle)

        self.assertEqual(report.local_license_path, "license.lic")
        self.assertIn("get_expired_check.bat", report.local_verifiers)
        self.assertIn("get_device_fingerprint.bat", report.machine_fingerprint_scripts)
        self.assertEqual(report.base_url, "http://127.0.0.1:9802")
        self.assertEqual(report.remote_http_base_url, "http://127.0.0.1:34781/api")
        self.assertIn("/account/info", report.account_endpoints)
        self.assertIn("/account/activate", report.account_endpoints)
        self.assertIn("/account/exchange", report.account_endpoints)
        self.assertEqual(report.client_secret, "tk_laozhou")
        self.assertTrue(report.activation_flow_detected)
        self.assertTrue(report.exchange_flow_detected)
        self.assertEqual(report.activation_status_codes, (404,))
        self.assertEqual(report.exchange_status_codes, (401,))
        self.assertIn("inviteCode", report.activation_input_fields)
        self.assertIn("redeemCode", report.exchange_input_fields)

    def test_prefers_primary_runtime_config_block_over_unrelated_defaults(self):
        ipc_main = "ipcMain.on('write-license',()=>{let filePath = path.join(getMainAppPath(), 'license.lic')})"
        bundle = """
const noise={tenantId:"000000",clientId:"sword",clientSecret:"sword_secret"};
const fr={tenantId:"591237",clientId:"tiktok",clientSecret:"tk_laozhou",baseUrl:"http://127.0.0.1:9802",remoteHttpBaseUrl:"http://127.0.0.1:34781/api",client_code:"tkqy"};
const Ff="account",gKe=e=>It.get(Ff+"/info",e),_Ke=e=>It.get(Ff+"/activate",e),CKe=e=>It.get(Ff+"/exchange",e),Jl={info:gKe,activate:_Ke,exchange:CKe};
"""
        report = extract_auth_logic(ipc_main, bundle)

        self.assertEqual(report.tenant_id, "591237")
        self.assertEqual(report.client_id, "tiktok")
        self.assertEqual(report.client_secret, "tk_laozhou")
        self.assertEqual(report.client_code, "tkqy")

    def test_prefers_tkqy_runtime_config_over_default_store_state(self):
        ipc_main = "ipcMain.on('write-license',()=>{let filePath = path.join(getMainAppPath(), 'license.lic')})"
        bundle = """
const Uo=nv("app.config",{state:()=>({tenantId:"000000",clientId:"sword",grantType:"password",clientSecret:"sword_secret",client_code:""})});
const fr={tenantId:"591237",clientId:"tiktok",clientSecret:"tk_laozhou",baseUrl:"http://127.0.0.1:9802",remoteHttpBaseUrl:"http://127.0.0.1:34781/api",remoteHttpBaseUrlList:[{id:"line1",path:"http://127.0.0.1:34781/api",label:"线路1"},{id:"line2",path:"http://127.0.0.1:34781/api",label:"线路2"}],client_code:"tkqy"};
const Ff="account",mKe=e=>It.get(Ff+"/get_login_qr_data",e),hKe=e=>It.post(Ff+"/login",e),vKe=e=>It.get(Ff+"/check",e,{notShowErrorMsg:!0}),gKe=e=>It.get(Ff+"/info",e,{notShowErrorMsg:!0}),_Ke=e=>It.get(Ff+"/activate",e),CKe=e=>It.get(Ff+"/exchange",e),Jl={getQRCode:mKe,check:vKe,info:gKe,activate:_Ke,exchange:CKe,login:hKe};
const c={inviteCode:"",redeemCode:""};
const flow=()=>{i.value==404&&Jl.activate(c).then(y=>{y&&y.code==200&&s()}),i.value==401&&Jl.exchange(c).then(y=>{y&&y.code==200&&s()})};
"""

        report = extract_auth_logic(ipc_main, bundle)

        self.assertEqual(report.tenant_id, "591237")
        self.assertEqual(report.client_id, "tiktok")
        self.assertEqual(report.client_secret, "tk_laozhou")
        self.assertEqual(report.remote_http_base_url, "http://127.0.0.1:34781/api")
        self.assertIn("http://127.0.0.1:34781/api", report.remote_http_base_url_list)
        self.assertEqual(report.activation_status_codes, (404,))
        self.assertEqual(report.exchange_status_codes, (401,))


class RecoverBundleAuthReportTests(unittest.TestCase):
    def test_writes_auth_logic_reports_when_electron_files_exist(self):
        with TemporaryDirectory() as td:
            root = Path(td) / 'bundle'
            out_dir = Path(td) / 'report'
            (root / 'resources').mkdir(parents=True)
            (root / 'resources' / 'app.asar').write_bytes(b'asar')
            (root / 'service').mkdir()
            (root / 'service' / 'tk_proxy_server.exe').write_bytes(b'')
            app_dir = out_dir / 'app_asar' / 'electron'
            dist_dir = out_dir / 'app_asar' / 'dist' / 'assets'
            app_dir.mkdir(parents=True)
            dist_dir.mkdir(parents=True)
            (app_dir / 'ipcMain.js').write_text("ipcMain.on('write-license',()=>{let filePath = path.join(getMainAppPath(), 'license.lic')})", encoding='utf-8')
            (dist_dir / 'index.d117fc66.js').write_text('const fr={baseUrl:"http://127.0.0.1:9802",remoteHttpBaseUrl:"http://127.0.0.1:34781/api",tenantId:"591237",clientId:"tiktok",clientSecret:"tk_laozhou",client_code:"tkqy"};const Ff="account",gKe=e=>It.get(Ff+"/info",e),_Ke=e=>It.get(Ff+"/activate",e),CKe=e=>It.get(Ff+"/exchange",e),hKe=e=>It.post(Ff+"/login",e),Jl={info:gKe,activate:_Ke,exchange:CKe,login:hKe};i.value==404&&Jl.activate(c).then(y=>{});i.value==401&&Jl.exchange(c).then(y=>{})', encoding='utf-8')

            recover_bundle(installer_path=None, extracted_root=root, output_root=out_dir, extract_asar=False, extract_pyinstaller=False)

            self.assertTrue((out_dir / 'auth_logic.json').exists())
            self.assertTrue((out_dir / 'auth_logic.md').exists())
            payload = json.loads((out_dir / 'auth_logic.json').read_text(encoding='utf-8'))
            self.assertEqual(payload['remote_http_base_url'], 'http://127.0.0.1:34781/api')
            self.assertIn('/account/activate', payload['account_endpoints'])


class ApiSurfaceScanTests(unittest.TestCase):
    def test_scan_api_surface_extracts_remote_urls_and_endpoints(self):
        with TemporaryDirectory() as td:
            root = Path(td) / 'report'
            dist_dir = root / 'app_asar' / 'dist' / 'assets'
            dist_dir.mkdir(parents=True)
            (dist_dir / 'index.sample.js').write_text(
                '''
const fr={remoteHttpBaseUrl:"http://127.0.0.1:34781/api",remoteHttpBaseUrlList:[
{id:"line1",path:"http://127.0.0.1:34781/api",label:"线路1"},
{id:"line2",path:"https://api.smdbs.com/api",label:"线路2"}],client_code:"tkqy"};
const Ff="account";
const login=e=>It.post(Ff+"/login",e);
const info=e=>It.get(Ff+"/info",e,{notShowErrorMsg:!0});
const changePassword=e=>It.post("td-user/update-password",e,{baseURL:fr.remoteHttpBaseUrl});
''',
                encoding='utf-8',
            )

            report = scan_api_surface(root, root)

            self.assertTrue((root / 'api_surface.json').exists())
            self.assertTrue((root / 'api_surface.md').exists())
            self.assertIn('http://127.0.0.1:34781/api', report.remote_base_urls)
            self.assertIn('https://api.smdbs.com/api', report.legacy_remote_urls)
            self.assertIn('POST /account/login', report.endpoints)
            self.assertIn('GET /account/info', report.endpoints)
            self.assertIn('POST /td-user/update-password', report.endpoints)

    def test_scan_api_surface_ignores_non_http_client_getters(self):
        with TemporaryDirectory() as td:
            root = Path(td) / 'report'
            dist_dir = root / 'app_asar' / 'dist' / 'assets'
            dist_dir.mkdir(parents=True)
            (dist_dir / 'index.sample.js').write_text(
                '''
const It=lM({baseURL:"http://127.0.0.1:34781/api"});
const Foo={get:(name)=>name};
const Ff="account";
const info=e=>It.get(Ff+"/info",e);
const fake=()=>Foo.get("length");
''',
                encoding='utf-8',
            )

            report = scan_api_surface(root, root)

            self.assertIn('GET /account/info', report.endpoints)
            self.assertNotIn('GET /length', report.endpoints)


class ApiSurfaceCliTests(unittest.TestCase):
    def test_scan_apis_command_writes_reports(self):
        with TemporaryDirectory() as td:
            root = Path(td) / 'report'
            dist_dir = root / 'app_asar' / 'dist' / 'assets'
            dist_dir.mkdir(parents=True)
            (dist_dir / 'index.sample.js').write_text(
                'const fr={remoteHttpBaseUrl:"http://127.0.0.1:34781/api"};const Ff="account";const info=e=>It.get(Ff+"/info",e);',
                encoding='utf-8',
            )

            exit_code = main(['scan-apis', '--input-root', str(root)])

            self.assertEqual(exit_code, 0)
            payload = json.loads((root / 'api_surface.json').read_text(encoding='utf-8'))
            self.assertEqual(payload['remote_base_urls'], ['http://127.0.0.1:34781/api'])
            self.assertIn('GET /account/info', payload['endpoints'])


if __name__ == '__main__':
    unittest.main()
