"""Regression checks for high-risk control paths without a physical TV."""
import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "adb_fulltv"


def method(file, name, namespace=None):
    tree = ast.parse((ROOT / file).read_text(encoding="utf-8"))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == name)
    scope = {"asyncio": asyncio, "HomeAssistantError": RuntimeError, **(namespace or {})}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(ROOT / file), "exec"), scope)
    return scope[name]


class TestReliability(IsolatedAsyncioTestCase):
    async def test_power_already_on_does_not_send_toggle(self):
        client = SimpleNamespace(_power_lock=asyncio.Lock(), get_is_on_cached=lambda: True,
                                 _adb=SimpleNamespace(shell=AsyncMock()), send_key=AsyncMock())
        await method("tv_client.py", "_set_power")(client, True)
        client._adb.shell.assert_not_awaited()
        client.send_key.assert_not_awaited()

    async def test_sleep_is_not_toggle(self):
        client = SimpleNamespace(_power_lock=asyncio.Lock(), get_is_on_cached=lambda: True,
                                 _adb=SimpleNamespace(shell=AsyncMock(return_value="")),
                                 send_key=AsyncMock(), _adb_is_on=True)
        await method("tv_client.py", "_set_power")(client, False)
        client._adb.shell.assert_awaited_once_with("input keyevent 223")
        self.assertIsNone(client._adb_is_on)

    async def test_unmute_sends_when_needed(self):
        client = SimpleNamespace(_volume_lock=asyncio.Lock(), volume_info={"muted": True},
                                 send_key=AsyncMock())
        await method("tv_client.py", "set_muted")(client, False)
        client.send_key.assert_awaited_once_with("VOLUME_MUTE")

    async def test_failed_capture_never_returns_old_frame(self):
        client = SimpleNamespace(_capture_lock=asyncio.Lock(), get_is_on_cached=lambda: True,
                                 _screenshot=b"old", _screenshot_at=-1000000,
                                 _adb=SimpleNamespace(screenshot=AsyncMock(return_value=None)),
                                 screenshot_error=None)
        self.assertIsNone(await method("tv_client.py", "get_screenshot")(client))
        self.assertIsNone(client._screenshot)
        self.assertEqual(client.screenshot_error, "capture_failed_or_invalid_png")

    async def test_off_screen_does_not_capture(self):
        client = SimpleNamespace(_capture_lock=asyncio.Lock(), get_is_on_cached=lambda: False,
                                 _screenshot=b"old", _adb=SimpleNamespace(screenshot=AsyncMock()))
        self.assertIsNone(await method("tv_client.py", "get_screenshot")(client))
        client._adb.screenshot.assert_not_awaited()


    async def test_capture_falls_back_to_base64_shell(self):
        import base64
        import binascii
        import logging
        png = b"\x89PNG\r\n\x1a\n" + b"test"
        device = SimpleNamespace(
            exec_out=AsyncMock(return_value=b"unsupported"),
            shell=AsyncMock(side_effect=[b"unsupported", base64.b64encode(png)]),
        )
        client = SimpleNamespace(
            _lock=asyncio.Lock(), _dev=device,
            _ensure_connected=AsyncMock(return_value=True),
            disconnect=AsyncMock(), last_error=None,
        )
        capture = method("adb_lite.py", "screenshot", {
            "base64": base64, "binascii": binascii, "_LOGGER": logging.getLogger(__name__),
        })
        self.assertEqual(await capture(client), png)
        self.assertEqual(device.shell.await_count, 2)
        self.assertEqual(device.shell.await_args_list[0].args[0], "screencap -p")
        self.assertEqual(device.shell.await_args.args[0], "screencap -p | base64")
        self.assertIsNone(client.last_error)

    async def test_capture_rejects_invalid_base64(self):
        import base64
        import binascii
        import logging
        device = SimpleNamespace(
            exec_out=AsyncMock(return_value=b"unsupported"),
            shell=AsyncMock(return_value=b"not a png!"),
        )
        client = SimpleNamespace(
            _lock=asyncio.Lock(), _dev=device,
            _ensure_connected=AsyncMock(return_value=True),
            disconnect=AsyncMock(), last_error=None,
        )
        capture = method("adb_lite.py", "screenshot", {
            "base64": base64, "binascii": binascii, "_LOGGER": logging.getLogger(__name__),
        })
        self.assertIsNone(await capture(client))
        self.assertIn("base64", client.last_error)


    async def test_capture_repairs_only_proven_shell_newline_expansion(self):
        import base64
        import binascii
        import logging
        png = b"\x89PNG\r\n\x1a\n" + b"data\r\n"
        device = SimpleNamespace(
            exec_out=AsyncMock(return_value=b"unsupported"),
            shell=AsyncMock(return_value=png.replace(b"\n", b"\r\n")),
        )
        client = SimpleNamespace(
            _lock=asyncio.Lock(), _dev=device,
            _ensure_connected=AsyncMock(return_value=True),
            disconnect=AsyncMock(), last_error=None,
        )
        capture = method("adb_lite.py", "screenshot", {
            "base64": base64, "binascii": binascii, "_LOGGER": logging.getLogger(__name__),
        })
        self.assertEqual(await capture(client), png)
        device.shell.assert_awaited_once()
