"""Optional local-only Playwright integration check. Run python tests/browser_smoke.py."""

from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import evaluator
from lantern.model import Policy


def export(page, button):
    with page.expect_download() as pending:
        page.locator(button).click()
    file = pending.value
    assert file.suggested_filename.endswith(".json")
    data = json.loads(file.path().read_text(encoding="utf8"))
    assert data["format"] == "lantern-practice-1"
    assert data["trainingSeed"] == 113
    assert int(data["seed"]) == (1 << 60) + data["index"] - 1
    assert data["family"] == "async" and data["mode"] == "burst"
    assert [r["arm"] for r in data["runs"]][-2:] == ["C1", "B5"]
    if button == "#peer-export":
        assert data["type"] == "challenge" and data["runs"][0]["arm"] == "human"
    else:
        assert data["type"] == "replay" and len(data["runs"]) == 2
    for run in data["runs"]:
        ep = evaluator.make(data["family"], int(data["seed"]), data["mode"])
        if run["arm"] != "human":
            blob = (ROOT / "models/113" / (run["arm"] + ".bin")).read_bytes()
            assert sha256(blob).hexdigest() == run["model"]
            policy = Policy(blob)
        else:
            policy = None
        assert len(run["log"]) == 18
        for tick in run["log"]:
            assert bytes(tick["frame"]) == ep.frame
            if policy:
                assert policy.step(ep.frame) == tick["action"]
                assert list(policy.state()) == tick["state"]
            ep.step(tick["action"])
        assert ep.frame is None
        assert run["result"] == dict(success=ep.success, failure=ep.failure, reward=ep.total_reward)
    return data


def check(browser, width, height):
    page = browser.new_page(viewport={"width": width, "height": height}, offline=True)
    errors, requests = [], []
    page.set_default_timeout(4000)
    page.on("request", lambda request: requests.append(request.url))
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.clock.install()
    page.goto((ROOT / "web/index.html").as_uri())
    loc = page.locator
    assert loc(".card").count() == 2
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    rects = loc(".card").evaluate_all("cards => cards.map(c=>c.getBoundingClientRect())")
    if width < 760:
        assert rects[1]["top"] >= rects[0]["bottom"]
    else:
        assert rects[1]["left"] >= rects[0]["right"]
    loc("#family").select_option("async")
    loc("#mode").select_option("burst")
    loc("#seed").select_option(index=31)
    assert "Unseen" in loc("#split").text_content()
    loc("#step").click()
    assert loc("#tick").text_content() == "Tick 2 / 18"
    loc("#reset").click()
    assert loc("#tick").text_content() == "Tick 1 / 18"
    loc("#speed").select_option("280")
    loc("#play").click()
    page.clock.run_for(750)
    loc("#play").click()
    assert "Paused" in loc("#status").text_content()
    paused = loc("#tick").text_content()
    page.clock.run_for(500)
    assert loc("#tick").text_content() == paused
    loc("#play").click()
    page.clock.run_for(5200)
    assert loc("#step").is_disabled()
    assert loc("#status").text_content() == "Run complete"
    assert loc(".turn").count() == 6
    loc('.cell[data-pos="1"]').first.click()
    assert loc("#status").text_content() == "Trace review"
    loc("#latest").click()
    original = export(page, "#export")
    assert original["index"] == 32
    loc("#challenge").click()
    loc("#begin").click()
    for choice in ("#minus", "#plus", "#minus"):
        page.clock.run_for(6800)
        assert loc(choice).is_visible()
        loc(choice).click()
    page.clock.run_for(1200)
    assert loc("#countdown").text_content() == "Complete"
    challenge = export(page, "#peer-export")
    assert challenge["index"] == 1
    loc("#exit").click()
    assert export(page, "#export") == original
    loc("#challenge").click()
    loc("#begin").click()
    page.clock.fast_forward(61000)
    assert loc("#countdown").text_content() == "Time up"
    loc("#exit").click()
    assert not errors and loc("#error").is_hidden(), errors
    assert not [url for url in requests if not url.startswith(("file:", "blob:"))], requests
    page.close()
    print(f"{width}x{height} offline, playback, challenge and export replay passed")


if __name__ == "__main__":
    started = perf_counter()
    with sync_playwright() as play:
        browser = play.chromium.launch(headless=True)
        print("Chromium", browser.version)
        for size in ((1440, 1000), (390, 844)):
            check(browser, *size)
        browser.close()
    print(f"Browser smoke passed in {perf_counter()-started:.2f}s")
