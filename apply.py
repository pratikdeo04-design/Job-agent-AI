import re, pathlib, datetime as dt
import core, docs
SHOTS = pathlib.Path("shots"); SHOTS.mkdir(exist_ok=True)
DONE = ("Applied", "Application verified")
def platform(url):
    return ("greenhouse" if "greenhouse.io" in url else "lever" if "lever.co" in url else None)
def known_fields(p):
    n = p["name"].split(); digits = re.sub(r"\D", "", p["phone"])
    return [(r"first name", n[0]), (r"last name|surname", n[-1]), (r"^(full )?name\b", p["name"]), (r"e-?mail", p["email"]),
            (r"phone|mobile", digits), (r"linkedin", p["linkedin"]), (r"^(current )?(city|location)", p["city"])]
CAPTCHA = "iframe[src*='recaptcha'], iframe[src*='hcaptcha'], .g-recaptcha, .h-captcha, [data-sitekey]"
MISSING_JS = """() => [...document.querySelectorAll('input,select,textarea')].filter(e => (e.required || e.getAttribute('aria-required')=='true')
  && e.offsetParent !== null && e.type!='hidden' && e.type!='checkbox' && (e.type=='file' ? !e.files.length : !e.value))
  .map(e => (e.labels && e.labels[0] ? e.labels[0].innerText : e.getAttribute('aria-label') || e.name || e.id).trim())"""
def fill_page(page, resume, cover=None, p=docs.P):
    """Fills only verified profile data. Returns (status, details). Never guesses custom questions."""
    if page.locator(CAPTCHA).count():
        return "paused", "CAPTCHA/human verification present - complete it yourself"
    for pat, val in known_fields(p):
        try:
            loc = page.get_by_label(re.compile(pat, re.I)).first
            if loc.count() and loc.is_visible() and not loc.input_value(): loc.fill(val)
        except Exception: pass
    files = page.locator("input[type=file]")
    for i in range(files.count()):
        el = files.nth(i); tag = (el.get_attribute("name") or "") + (el.get_attribute("id") or "")
        if re.search("cover", tag, re.I):
            if cover: el.set_input_files(cover)
        elif i == 0 or re.search("resume|cv", tag, re.I): el.set_input_files(resume)
    miss = page.evaluate(MISSING_JS)
    return ("needs_input", miss) if miss else ("ready", [])
def verified(page, before_url):
    try: page.wait_for_function("() => /thank you|application (has been )?(submitted|received)|successfully submitted/i.test(document.body.innerText)", timeout=15000)
    except Exception: return "confirmation" in page.url and page.url != before_url
    return True
def apply(job_id, resume, cover=None, submit=False, headless=False):
    from playwright.sync_api import sync_playwright
    c = core.db(); j = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if j["status"] in DONE: return {"status": "duplicate", "detail": "already applied"}
    url = "https://" + j["url"]; pf = platform(url)
    if not pf: return {"status": "unsupported", "detail": "no adapter; apply manually via link"}
    if pf == "lever" and not url.endswith("/apply"): url += "/apply"
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=headless); page = b.new_page(); page.goto(url, timeout=45000)
        st, det = fill_page(page, resume, cover); shot = str(SHOTS / f"{job_id}_{dt.datetime.now():%H%M%S}.png"); page.screenshot(path=shot, full_page=True)
        res = {"status": st, "detail": det, "screenshot": shot}
        if st == "ready" and submit:
            before = page.url; page.get_by_role("button", name=re.compile("submit", re.I)).first.click()
            ok = verified(page, before); res["status"] = "verified" if ok else "submitted_unverified"
            page.screenshot(path=shot.replace(".png", "_after.png"))
            if ok: c.execute("UPDATE jobs SET status='Application verified' WHERE id=?", (job_id,)); c.commit()
        b.close(); return res
