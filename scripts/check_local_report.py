"""Optional development browser check for a generated offline report.

Usage: python scripts/check_local_report.py path/to/report.html [--screenshot out.png]
Requires development-only Playwright and its Chromium browser. Install separately
with ``python -m pip install playwright`` and ``python -m playwright install chromium``.
This checks presentation and recorded-data downloads, not simulation validity.
"""

from __future__ import annotations

import argparse
import base64
import csv
import gzip
import json
import re
import tempfile
from pathlib import Path


def check_report(report_path: Path, screenshot_path: Path | None = None) -> dict:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Optional development check requires Playwright; see this script's installation instructions") from exc

    source = report_path.read_text(encoding="utf-8")
    matched = re.search(r'<script type="application/json" id="payload">(.*?)</script>', source, re.S)
    if not matched:
        raise ValueError("Not a local simulation report: recorded payload missing")
    encoded = json.loads(matched.group(1))
    if encoded.get("encoding") != "gzip-base64":
        raise ValueError("Unsupported recorded payload encoding")
    data = json.loads(gzip.decompress(base64.b64decode(encoded["data"])))
    frames = data.get("animation")
    checks = []
    with sync_playwright() as playwright, tempfile.TemporaryDirectory() as downloads:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1050})
        errors, network_requests = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.on("request", lambda request: network_requests.append(request.url) if request.url.startswith(("http://", "https://")) else None)
        page.goto(report_path.resolve().as_uri())
        page.wait_for_function("document.getElementById('stamp').textContent.includes('frame') || document.getElementById('play').disabled")
        assert not errors, f"Browser errors: {errors}"
        assert not network_requests, "Offline report made network requests"
        status = data["analysis"]["numerical_status"].replace("_", " ")
        assert page.locator("header .badge").inner_text() == status
        checks.append("offline load and faithful numerical status")

        if frames:
            count = len(frames["time_s"])
            assert int(page.locator("#frame").get_attribute("max")) == count - 1
            page.locator("#frame").evaluate("(element, last)=>{element.value=last;element.dispatchEvent(new Event('input'))}", count - 1)
            assert f"frame {count} / {count}" in page.locator("#stamp").inner_text()
            checks.append("actual recorded frame slider")
            if count > 1:
                stamp = page.locator("#stamp").inner_text()
                page.locator("#play").click()
                page.wait_for_function("(old)=>document.getElementById('stamp').textContent !== old", arg=stamp)
                page.locator("#play").click()
                checks.append("playback frame advancement")
            has_stress = "nodal_stress_mpa" in frames
            assert page.locator('#field option[value="stress"]').count() == int(has_stress)
            if has_stress:
                page.locator("#field").select_option("stress")
                assert "MPa" in page.locator("#fieldrange").inner_text()
                checks.append("actual stress field availability")
            page.locator("#field").select_option("disp")
            before = page.locator("#scene").evaluate("element=>element.toDataURL()")
            bounds = page.locator("#scene").bounding_box()
            x, y = bounds["x"] + bounds["width"] / 2, bounds["y"] + bounds["height"] / 2
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + 100, y + 20, steps=5)
            page.mouse.up()
            assert before != page.locator("#scene").evaluate("element=>element.toDataURL()")
            checks.append("orbit camera changes rendered view")
        else:
            assert page.locator("#play").is_disabled()
            assert page.locator("#field").is_disabled()
            checks.append("absent solver frames remain unavailable")

        for button, filename in (("#csv", "history.csv"), ("#json", "analysis.json")):
            with page.expect_download() as download_event:
                page.locator(button).click()
            download = download_event.value
            assert download.suggested_filename == filename
            destination = Path(downloads) / filename
            download.save_as(destination)
            if filename.endswith(".json"):
                actual = json.loads(destination.read_text(encoding="utf-8"))
                assert actual == {"analysis": data["analysis"], "metadata": data["metadata"]}
            else:
                with destination.open(newline="", encoding="utf-8") as stream:
                    rows = list(csv.DictReader(stream))
                assert len(rows) == len(data["history"]["time_s"])
                assert list(rows[0]) == list(data["history"])
                for key, values in data["history"].items():
                    assert all(float(row[key]) == value for row, value in zip(rows, values)), f"CSV values changed for {key}"
        checks.append("CSV/JSON downloads preserve all recorded values")

        page.evaluate("window.scrollTo(0,0)")
        if screenshot_path is not None:
            screenshot_path.parent.mkdir(parents=True, exist_ok=True)
            if frames:
                peak_time = data["analysis"]["metrics"]["peak_force_time_s"]
                index = min(range(len(frames["time_s"])), key=lambda i: abs(frames["time_s"][i] - peak_time))
                page.locator("#frame").evaluate("(element, index)=>{element.value=index;element.dispatchEvent(new Event('input'))}", index)
                if "nodal_stress_mpa" in frames:
                    page.locator("#field").select_option("stress")
            page.screenshot(path=str(screenshot_path))
        for width in (390, 1440):
            page.set_viewport_size({"width": width, "height": 844})
            page.wait_for_timeout(100)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), f"Horizontal overflow at {width}px"
        assert not errors, f"Browser errors: {errors}"
        checks.append("desktop/mobile layouts without horizontal overflow")
        browser.close()
    return {"presentation_checks": "passed", "simulation_status": data["analysis"]["numerical_status"],
            "report": str(report_path.resolve()), "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    print(json.dumps(check_report(args.report, args.screenshot), indent=2))


if __name__ == "__main__":
    main()
