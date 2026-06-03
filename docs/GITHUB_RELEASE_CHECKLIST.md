# GitHub Release Checklist

- [ ] `.env` is not committed.
- [ ] `firmware/*/wifi_config.h` uses placeholder SSID/password or intentionally public demo values.
- [ ] `data/*.db` is not committed.
- [ ] Captured images under `captures/` are not committed.
- [ ] `.venv/` and `.tools/` are not committed.
- [ ] Run `python -m compileall server tools` before release.
- [ ] Test `test_wifi_camera.bat`, `test_wifi_board.bat`, `test_wifi_servo.bat` on hardware.
- [ ] Confirm servo angles do not hit mechanical hard-stops.
