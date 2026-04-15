# TK起源 Authorization Logic

## Local License

- License file: license.lic
- Expiry check scripts: get_expired_check.sh, get_expired_check.bat
- Machine fingerprint scripts: get_device_fingerprint.sh, get_device_fingerprint.bat

## Remote Account Flow

- Local API base: http://127.0.0.1:9802
- Remote HTTP base: http://127.0.0.1:34781/api
- Remote line list: http://127.0.0.1:34781/api
- Tenant/client: tenantId=591237, clientId=tiktok, clientSecret=tk_laozhou, client_code=tkqy
- Activation flow detected: yes
- Activation status codes: 404
- Activation input fields: inviteCode, device_no, deviceNo
- Exchange flow detected: yes
- Exchange status codes: 401
- Exchange input fields: redeemCode, device_no, deviceNo

## Account Endpoints

- /account/get_login_qr_data
- /account/login
- /account/check
- /account/info
- /account/activate
- /account/reset_password
- /account/get_open_times
- /account/exchange
- /account/logout
- /account/version
