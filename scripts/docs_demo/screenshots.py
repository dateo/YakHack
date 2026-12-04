"""
Retake the screenshots in docs/user/images from the running docs demo (run.py), 1440 x 900.

    python scripts/docs_demo/screenshots.py [--base http://127.0.0.1:8010] [--out docs/user/images] [step ...]

Needs Playwright for Python with Chromium (pip install playwright; playwright install chromium).
Start from a fresh demo: the steps change its data (answers, a frozen codebook) and the
access log is taken last so it shows them. Steps: projects, recording, ask_pages,
questionnaires, wizard, analysis, ops.
"""
import argparse, traceback
from playwright.sync_api import sync_playwright

_args = argparse.ArgumentParser(description="Retake the docs screenshots from the docs demo.")
_args.add_argument("--base", default="http://127.0.0.1:8010")
_args.add_argument("--out", default="docs/user/images")
_args.add_argument("steps", nargs="*")
ARGS = _args.parse_args()
B = ARGS.base.rstrip("/")
OUT = ARGS.out
only = set(ARGS.steps)
HIDE = """() => { for (const el of document.querySelectorAll('div,section,aside')) {
  if (el.children.length < 6 && (el.textContent||'').trim().startsWith('Sign-in is off')) { el.style.display='none'; return true; } } return false; }"""


def settle(pg, ms=900):
    pg.wait_for_timeout(ms)
    pg.evaluate(HIDE)
    pg.mouse.move(1439, 899)
    pg.wait_for_timeout(200)


def shot(pg, name, full=False):
    settle(pg)
    pg.screenshot(path=f"{OUT}/{name}.png", full_page=full)
    print("ok", name, flush=True)


def go(pg, path):
    pg.goto(B + path)
    pg.wait_for_timeout(1200)


def ask(pg, question, project="Stadtfunk"):
    pg.get_by_label("About").select_option(label=project) if pg.get_by_label("About").count() else None
    box = pg.get_by_placeholder("Ask a question")
    box.fill(question)
    box.press("Enter")
    pg.get_by_text("Ask next").wait_for(timeout=30000)
    pg.wait_for_timeout(800)
    pg.evaluate("window.scrollTo(0, 0); document.querySelectorAll('main, [data-scroll]').forEach(e => e.scrollTop = 0)")


STEPS = []
def step(fn):
    STEPS.append(fn); return fn


@step
def ask_pages(pg):
    go(pg, "/ask")
    ask(pg, "Was kosten die neuen Radwege, und was fällt dafür weg?")
    shot(pg, "ask-answer")
    pg.get_by_role("button", name="New conversation").click()
    ask(pg, "Über welche Themen sollen wir mehr Folgen machen?")
    shot(pg, "ask-questionnaire-answer")
    go(pg, "/ask/saved")
    shot(pg, "saved-answers")
    pg.locator('[data-testid="saved-answer"] a').last.click()
    pg.wait_for_timeout(1200)
    shot(pg, "saved-answer")


@step
def projects(pg):
    go(pg, "/podcasts")
    shot(pg, "projects-list")
    pg.get_by_role("button", name="Create project").first.click()
    pg.locator("#podcast-name").fill("Wirtschaft vor Ort")
    pg.locator("#podcast-description").fill("Gespräche mit Betrieben aus der Region.")
    t = pg.locator("#team-newsroom")
    if t.count():
        t.check()
    shot(pg, "project-create")
    pg.keyboard.press("Escape")
    go(pg, "/podcasts/Stadtfunk")
    shot(pg, "project-recordings")
    for button, name in (("Upload recordings", "upload-recordings"), ("Settings", "project-settings"), ("Teams", "project-teams")):
        go(pg, "/podcasts/Stadtfunk")
        pg.get_by_role("button", name=button).first.click()
        shot(pg, name)
        pg.keyboard.press("Escape")


@step
def recording(pg):
    go(pg, "/episodes/demo-stadtfunk-12")
    pg.get_by_text("How to read the checks").click()
    shot(pg, "recording-page")
    go(pg, "/episodes/demo-stadtfunk-12")
    pg.get_by_role("button", name="review").nth(3).click()
    shot(pg, "statement-review")
    pg.keyboard.press("Escape")
    go(pg, "/episodes/demo-stadtfunk-12")
    pg.get_by_text("How this was made").click()
    pg.get_by_text("How this was made").scroll_into_view_if_needed()
    shot(pg, "how-this-was-made")


@step
def questionnaires(pg):
    go(pg, "/questionnaires")
    shot(pg, "questionnaires-list")
    pg.get_by_text("Hörerumfrage Herbst 2026").first.click()
    pg.wait_for_timeout(800)
    shot(pg, "questionnaire-questions")
    go(pg, "/questionnaires")
    pg.get_by_role("button", name="Answer", exact=True).first.click()
    pg.wait_for_timeout(1000)
    w = pg.get_by_role("button", name="Withdraw my answer")
    if w.count():
        w.click()
        pg.wait_for_timeout(1000)
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(500)
        pg.get_by_role("button", name="Answer", exact=True).first.click()
        pg.wait_for_timeout(1000)
    sheet = pg.locator("dialog[open]").last
    sheet.get_by_label("4", exact=True).first.check()
    sheet.get_by_label("Verkehr", exact=True).check()
    sheet.get_by_label("Wohnen", exact=True).check()
    sheet.get_by_label("Bei der Arbeit", exact=True).check()
    sheet.locator("textarea").last.fill("Eine Folge über die neue Stadtbibliothek und ihre längeren Öffnungszeiten.")
    pg.wait_for_timeout(300)
    shot(pg, "questionnaire-answer")
    sheet.get_by_role("button", name="Send answer").click()
    pg.wait_for_timeout(1000)
    go(pg, "/questionnaires")
    pg.get_by_role("button", name="Results", exact=True).first.click()
    pg.wait_for_timeout(1200)
    shot(pg, "questionnaire-results")


@step
def wizard(pg):
    go(pg, "/questionnaires")
    pg.get_by_role("button", name="New questionnaire").click()
    pg.wait_for_timeout(600)
    pg.locator("#w-project").select_option("Stadtfunk")
    pg.locator("#w-title").fill("Nach dem Interview")
    pg.get_by_role("button", name="Next").click()
    pg.get_by_role("button", name="Next").click()
    pg.wait_for_timeout(400)
    shot(pg, "questionnaire-wizard-start")
    pg.locator("#w-start-session-feedback").click()
    pg.get_by_role("button", name="Next").click()
    pg.get_by_role("button", name="Next").click()
    pg.wait_for_timeout(400)
    shot(pg, "questionnaire-wizard-try")
    pg.keyboard.press("Escape")


@step
def analysis(pg):
    go(pg, "/analysis")
    shot(pg, "analysis-projects")
    pg.get_by_text("Verkehrswende im Lokalpodcast").first.click()
    pg.wait_for_timeout(1200)
    shot(pg, "analysis-codebook")
    if pg.get_by_role("button", name="Freeze version 1").count():
        pg.locator("#cb-recode").check()
        pg.get_by_role("button", name="Freeze version 1").click()
        pg.wait_for_timeout(1500)
    pg.get_by_role("tab", name="Coding").click()
    pg.get_by_role("link", name="Review codings").first.wait_for(timeout=60000)
    pg.wait_for_timeout(1500)
    shot(pg, "analysis-coding")
    pg.get_by_role("link", name="Review codings").first.click()
    pg.wait_for_timeout(1500)
    shot(pg, "analysis-review")


@step
def ops(pg):
    go(pg, "/processing")
    shot(pg, "processing")
    go(pg, "/access-log")
    shot(pg, "access-log")


def main() -> None:
    order = ["projects", "recording", "ask_pages", "questionnaires", "wizard", "analysis", "ops"]
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1440, "height": 900})
        for fn in sorted(STEPS, key=lambda f: order.index(f.__name__)):
            if only and fn.__name__ not in only:
                continue
            try:
                fn(pg)
            except Exception:
                print("FAILED", fn.__name__, traceback.format_exc().splitlines()[-1], flush=True)
                pg.screenshot(path=f"{OUT}/fail-{fn.__name__}.png")
        b.close()


if __name__ == "__main__":
    main()
