"""Run the complete offline interface, including negative replay tests, in Chromium."""
import csv
import io
import json
from pathlib import Path
import sys
from time import perf_counter

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lantern2.design import ARMS, HOME  # noqa: E402
from lantern2.io import read  # noqa: E402
from lantern2.omissions import branch, verify_report  # noqa: E402
from lantern2.replay import verify_replay  # noqa: E402


def download(page, selector, extension=".json"):
    with page.expect_download() as download:
        page.locator(selector).click()
    result = download.value
    assert result.suggested_filename.endswith(extension)
    return result.path().read_bytes()


def load_file(page, data):
    page.locator("#importFile").set_input_files({"name": "replay.json",
                                                "mimeType": "application/json", "buffer": data})


def span(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.evaluate("""() => [...document.querySelectorAll('.machine, .instrument, .configure, .plots, .filterbar')]
      .filter(el=>el.offsetWidth).every(el=>el.scrollWidth<=el.clientWidth+1)""")


def loss_panel(page, original, width):
    loc = page.locator
    loc("#lossBtn").click()
    expect(loc("#lossOverview")).to_contain_text("406 ways")
    assert loc("#lossGrid .single").count() == 0 and loc("#lossGrid .double").count() == 2
    assert loc("#lossRows button").count() == 1
    assert page.evaluate("""() => ['lossPanel','lossStats','lossRows'].every(id=>{
        const el=document.getElementById(id); return el.scrollWidth<=el.clientWidth+1;})""")
    if width < 500:
        assert loc("#lossScroll").is_visible()
        loc("#lossLater").click()
        assert loc("#lossGrid").evaluate("el=>el.scrollLeft") > 0
        loc("#lossEarlier").click()
    loc('#lossGrid [data-signal="11"]').click()
    assert loc("#lossFilter").input_value() == "all"
    expect(loc("#lossRange")).to_contain_text("of 28")
    loc("#lossNext").click()
    expect(loc("#lossRange")).to_contain_text("5–8")
    loc("#lossPrev").click()
    loc("#lossFilter").select_option("minimal")
    loc("#lossClear").click()
    report = verify_report(download(page, "#lossSave"))
    assert report["source"] == json.loads(original)
    loc('[data-trial="271"]').click()
    assert loc("#scrub").input_value() == "17"
    expect(loc("#lossMessage")).to_contain_text("The route changed")
    doc, outcome = verify_replay(download(page, "#exportBtn"))
    assert doc == branch(report, 271) and outcome["A"] == (14, 5, False)
    # Opening and cancelling a different scan must preserve the undo destination.
    loc("#lossBtn").click()
    loc('#lossSides [data-side="B"]').click()
    expect(loc("#lossOverview")).to_contain_text("S3 failed")
    page.keyboard.press("Escape")
    loc("#lossBack").click()
    expect(loc('[data-trial="271"]')).to_be_visible()
    loc("#lossFilter").select_option("rerouted")
    assert loc("#lossRows button").count() > 0
    page.keyboard.press("Escape")
    assert download(page, "#exportBtn") == original
    loc("[data-preset=burst]").click()
    loc("#lossBtn").click()
    expect(loc("#lossOverview")).to_contain_text("703 ways")
    expect(loc("#lossStats")).to_contain_text("41 / 666")
    loc('[data-trial="29"]').click()
    expect(loc("#lossMessage")).to_contain_text("Fail → pass")
    assert loc("#scrub").input_value() == "35"
    doc, outcomes = verify_replay(download(page, "#exportBtn"))
    assert outcomes["A"][2] and doc["edits"][0]["tick"] == 25
    loc("[data-preset=capacity]").click()
    assert loc("#lossBanner").is_hidden()


def check(browser, width, height):
    page = browser.new_page(viewport={"width": width, "height": height}, offline=True,
                            reduced_motion="reduce")
    requests, errors = [], []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("request", lambda req: requests.append(req.url))
    page.set_default_timeout(6000)
    page.clock.install()
    page.goto((HOME/"web"/"index.html").as_uri())
    loc = page.locator
    loc("#title").wait_for()
    span(page)
    assert "evicted" in loc("#story").text_content()
    assert "Correct" in loc("#answerA").text_content() and "Missed" in loc("#answerB").text_content()
    loc("#story [data-jump]").click()
    assert loc("#scrub").input_value() == "11"
    assert "Eviction" in loc("#moment").text_content()
    loc("#nextSplit").click()
    assert loc("#scrub").input_value() == "12"
    original = download(page, "#exportBtn")
    doc, outcomes = verify_replay(original)
    assert outcomes["A"][2] and not outcomes["B"][2]
    load_file(page, b'{"tick":39,'+original[1:])
    expect(loc("#toast")).to_contain_text("Duplicate JSON key")
    assert download(page, "#exportBtn") == original
    loss_panel(page, original, width)
    loc("#branchBtn").click()
    assert loc("#editKind").input_value() == "erase"
    assert loc("#editValue").input_value() == "0"
    loc("#editor [type=submit]").click()
    assert "Chose positive" in loc("#answerA").text_content()
    assert loc("#branchBar").is_visible()
    erased = download(page, "#exportBtn")
    e, _ = verify_replay(erased)
    assert e["trace"]["B"] == doc["trace"]["B"] and e["trace"]["A"] != doc["trace"]["A"]
    loc("#undoAll").click()
    assert download(page, "#exportBtn") == original
    loc("[data-preset=credit]").click()
    assert loc("#scrub").input_value() == "30"
    assert "receipt" in loc("#story").text_content()
    loc("#story [data-jump]").click()
    loc("#branchBtn").click()
    loc("#editSide").select_option("AB")
    loc("#editKind").select_option("receipt")
    loc("#editValue").select_option("-1")
    loc("#editor [type=submit]").click()
    loc("#decisions button").first.click()
    loc("#branchBtn").click()
    loc("#editKind").select_option("force")
    loc("#editor [type=submit]").click()
    loc("#reset").click()
    loc("#branchBtn").click()
    loc("#editKind").select_option("votes")
    for i, v in enumerate((1, -1, 0)):
        loc("#vote"+str(i)).select_option(str(v))
    loc("#editor [type=submit]").click()
    loc("#inspect summary").click()
    expect(loc("#raw")).to_contain_text("Native data")
    span(page)
    edited = download(page, "#exportBtn")
    replay, _ = verify_replay(edited)
    assert len(replay["edits"]) == 4
    loc("#undoAll").click()
    load_file(page, edited)
    expect(loc("#toast")).to_contain_text("Replay verified")
    assert download(page, "#exportBtn") == edited
    loc("#lossBtn").click()
    loc('#lossSides [data-side="B"]').click()
    loc("#lossFilter").select_option("all")
    loc("#lossRows button").first.click()
    assert verify_replay(download(page, "#exportBtn"))[0]["trace"]["A"] == replay["trace"]["A"]
    loc("#lossBack").click()
    page.keyboard.press("Escape")
    assert download(page, "#exportBtn") == edited
    replay["trace"]["A"][0][3] = "0001"
    load_file(page, json.dumps(replay).encode())
    expect(loc("#toast")).to_contain_text("Replay rejected")
    assert download(page, "#exportBtn") == edited
    load_file(page, b"[]"*33000)
    expect(loc("#toast")).to_contain_text("64 KiB")
    load_file(page, b"{")
    expect(loc("#toast")).to_contain_text("Invalid JSON")
    loc("[data-preset=burst]").click()
    assert "Missed" in loc("#answerA").text_content()
    loc("#reset").click()
    loc("#speed").select_option("4")
    loc("#play").click()
    page.clock.run_for(640)
    loc("#play").click()
    paused = int(loc("#scrub").input_value())
    page.clock.run_for(900)
    assert 0 < paused < 39 and paused == int(loc("#scrub").input_value())
    loc("#play").click()
    page.clock.run_for(6800)
    assert loc("#next").is_disabled()
    assert "Mission complete" in loc("#moment").text_content()
    loc("#prev").click()
    assert loc("#scrub").input_value() == "38"
    loc("#guideBtn").click()
    assert loc("#guide").is_visible()
    page.keyboard.press("Escape")
    if width <= 760:
        loc("#configButton").click()
    loc("#panel").select_option("practice")
    loc("#family").select_option("offset")
    loc("#mode").select_option("silent")
    loc("#lossBtn").click()
    expect(loc("#lossRows")).to_contain_text("No eligible inputs")
    assert loc("#lossMap").is_hidden() and loc("#lossNext").is_disabled()
    page.keyboard.press("Escape")
    loc("#mode").select_option("volatile")
    loc("#fit").select_option("557")
    loc("#loads [data-load='6']").click()
    loc("#layout").fill("127")
    loc("#layout").press("Enter")
    assert loc("#layout").input_value() == "127"
    loc("#random").click()
    assert loc("#layout").input_value() != "127"
    for arm in ARMS:
        loc("#armB").select_option(arm)
        span(page)
    assert verify_replay(download(page, "#exportBtn"))[0]["config"]["panel"] == "practice"
    loc("[data-preset=capacity]").click()
    loc("[data-view=evidence]").click()
    span(page)
    assert "+13.57 pp" in loc("#pair").text_content()
    assert "1,870 A-only wins" in loc("#pair").text_content()
    loc("#chart [data-load='3']").click()
    assert loc("#pair [data-case=rescues]").is_disabled()
    loc("#chart [data-load='4']").click()
    loc("#pair [data-case=losses]").click()
    assert loc("#bench").is_visible()
    entered, scores = verify_replay(download(page, "#exportBtn"))
    assert scores["B"][2] and not scores["A"][2]
    loc("[data-view=evidence]").click()
    loc("#pair [data-case=losses]").click()
    cycled, _ = verify_replay(download(page, "#exportBtn"))
    assert cycled["config"] != entered["config"]
    loc("[data-view=evidence]").click()
    summary = read(HOME/"evidence"/"summary.json")
    loc("#resLoad").select_option("all")
    loc("#resA").select_option("ECHO")
    loc("#resB").select_option("RULE")
    for panel in ("primary", "confirmation", "stress", "valid"):
        loc("#resPanel").select_option(panel)
        modes = list(summary["stress"]) if panel == "stress" else ["mixed"]
        for mode in modes:
            if panel == "stress":
                loc("#resMode").select_option(mode)
                ref = summary["stress"][mode]["totals"]
            elif panel == "valid":
                ref = read(HOME/"freeze.json")["selection"]["wins"]
            else:
                ref = summary["panels"][panel]["totals"]
            table = download(page, "#downloadCsv", ".csv")
            rows = list(csv.DictReader(io.StringIO(table.decode("utf8"))))
            assert {r["controller"]: int(r["wins"]) for r in rows} == ref
    loc("#burstResults").click()
    assert "4.31 pp" in loc("#pair").text_content()
    loc("#resFamily").select_option("switchyard")
    loc("#resFit").select_option("331")
    loc("#leaderboard [data-arm=SUM]").click()
    assert loc("#resA").input_value() == "SUM"
    loc("#methods summary").click()
    span(page)
    loc("[data-view=classic]").click()
    classic = page.frame_locator("#classicFrame")
    expect(classic.locator(".card")).to_have_count(2)
    classic.locator("#step").click()
    assert "Tick 2" in classic.locator("#tick").text_content()
    classic.locator("#challenge").click()
    assert classic.locator("#begin").is_visible()
    loc("[data-view=bench]").click()
    assert verify_replay(download(page, "#exportBtn"))[0]["config"] == cycled["config"]
    loc("[data-view=risk]").click()
    span(page)
    assert "16.02%" in loc("#threshold").text_content()
    assert "7.64%" in loc("#threshold").text_content()
    assert "+4.53 pp" in loc("#estimate").text_content()
    loc("#reversal").focus()
    for _ in range(10):
        page.keyboard.press("ArrowRight")
    assert "+1.68 pp" in loc("#estimate").text_content()
    loc('#heat [data-p="70"][data-q="30"]').click()
    assert loc("#drift").input_value() == "70" and loc("#reversal").input_value() == "30"
    loc("#riskRef").select_option("RULE")
    loc("#driftKey").select_option("2")
    loc("#errorKey").select_option("1")
    assert loc("#riskLinks button").first.is_enabled()
    loc("#riskLinks button").first.click()
    risk, comparison = verify_replay(download(page, "#exportBtn"))
    assert risk["config"]["mode"] == "mask06" and risk["config"]["panel"] == "sensitivity"
    assert comparison["A"][2] and not comparison["B"][2]
    assert loc("#loads button").first.is_disabled()
    loc("#goResults").click()
    assert loc("#risk").is_visible()
    loc("#riskReset").click()
    assert loc("#reversal").input_value() == "0" and loc("#drift").input_value() == "21"
    assert "+4.53 pp" in loc("#estimate").text_content()
    assert not errors, errors
    assert not [url for url in requests if not url.startswith(("file:", "blob:", "data:"))], requests
    page.close()
    print(f"{width}x{height} offline, controls, branches, signal loss, import, 143 totals, reliability and v1 passed", flush=True)


if __name__ == "__main__":
    start = perf_counter()
    with sync_playwright() as play:
        browser = play.chromium.launch()
        print("Chromium", browser.version, flush=True)
        for dims in [(1440, 960), (390, 844)]:
            check(browser, *dims)
        browser.close()
    print(f"Browser v2 passed in {perf_counter()-start:.2f}s")
