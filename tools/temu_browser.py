"""Local, interactive Temu browser for the desktop launcher."""

import asyncio
from contextlib import suppress
import os
from pathlib import Path
import sys
from threading import Thread

from scrapers.temu import product_url


HOME_URL = "https://www.temu.com/"
BROWSER_MISSING = 3


def manual_url(text: str) -> str | None:
    url = text.strip()
    if not url or url.rstrip("/") in {"https://temu.com", HOME_URL.rstrip("/")}:
        return HOME_URL
    return product_url(url)


def _browser_profile(chromium, root: Path):
    bundled = Path(chromium.executable_path).is_file()
    if os.name == "nt" and (not bundled or (root / "edge").is_dir()):
        for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            directory = os.getenv(key)
            if directory and (Path(directory) / "Microsoft/Edge/Application/msedge.exe").is_file():
                return root / "edge", "msedge"
    if bundled:
        return root / "chromium", None
    return None


async def open_browser(url: str, root: Path, stop: asyncio.Event) -> int:
    from playwright.async_api import Error, async_playwright

    url = manual_url(url)
    if url is None:
        return 2
    async with async_playwright() as playwright:
        choice = _browser_profile(playwright.chromium, root)
        if choice is None:
            return BROWSER_MISSING
        directory, channel = choice
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        context = await playwright.chromium.launch_persistent_context(
            user_data_dir=directory, channel=channel, headless=False, chromium_sandbox=True,
            accept_downloads=False, no_viewport=True, timeout=30000,
        )
        try:
            context.on("close", lambda *_: stop.set())
            page = context.pages[0] if context.pages else await context.new_page()
            # Keep the window usable even if navigation fails or the user navigates elsewhere.
            navigation = asyncio.create_task(page.goto(url, wait_until="commit", timeout=15000))
            try:
                await stop.wait()
            finally:
                navigation.cancel()
                await asyncio.gather(navigation, return_exceptions=True)
        finally:
            with suppress(Error):
                await context.close()
    return 0


async def _run(url):
    from PySide6.QtCore import QStandardPaths

    data = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    if not data:
        return 1
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()

    # QProcess closes its stdin pipe when the launcher exits or requests shutdown.
    def watch_launcher():
        try:
            os.read(0, 1)
        except OSError:
            pass
        finally:
            with suppress(RuntimeError):
                loop.call_soon_threadsafe(stop.set)

    Thread(target=watch_launcher, daemon=True).start()
    return await open_browser(url, Path(data) / "DiscordBot" / "temu-browser", stop)


if __name__ == "__main__":
    try:
        code = asyncio.run(_run(sys.argv[1])) if len(sys.argv) == 2 else 2
    except Exception:
        # Report startup failure to the launcher without recording browser diagnostics or URLs.
        code = 1
    sys.exit(code)
