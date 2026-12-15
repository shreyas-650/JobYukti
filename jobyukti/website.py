"""Read-only website checks. No profile, uploads, clicks on Apply, or journal writes."""
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Error, TimeoutError

from jobyukti.application_forms import FORMS, HOSTS, HostedForm, block_reason, browser_page, target
from jobyukti.discovery.feeds import web_link


@dataclass(frozen=True)
class Website:
    status: str
    message: str
    url: str = ""
    assisted_url: str = ""


CLOSED = Website("Closed", "This job is closed or has been removed.")
UNSUPPORTED = Website("Not supported", "JobYukti couldn't read a Greenhouse or Lever form for this job. "
                      "Choose Open company website to apply, then record it here.")
RETRY = Website("Could not check", "The page did not load properly. Try again.")
BLOCKED = Website("Could not check", "Open the company website to check sign-in or human verification.")
GONE = re.compile(
    r"\b(?:this |the )?(?:job|posting|position|opening|role|vacancy)(?: posting)? (?:is |has been |was )?"
    r"(?:no longer (?:available|open|accepting applications)|closed|filled|removed|expired|not found)"
    r"|\b(?:no longer accepting applications (?:for this|for the) (?:role|job|position)|"
    r"applications (?:are|have) closed|job you (?:are|'re) looking for (?:is no longer|does not exist))", re.I)


def candidate(job, url):
    """Only accept actual hosted posting links or a job-specific embed."""
    parts = urlsplit(url)
    if (parts.netloc in HOSTS["Greenhouse"] and parts.scheme == "https"
            and parts.path.rstrip("/") == "/embed/job_app"):
        query = parse_qs(parts.query)
        if len(query.get("for", [])) != 1 or len(query.get("token", [])) != 1:
            return ""
        host = "job-boards.greenhouse.io" if parts.netloc == "boards.greenhouse.io" else parts.netloc
        url = f"https://{host}/{query['for'][0]}/jobs/{query['token'][0]}"
    try:
        return target(job, url)[1]
    except ValueError:
        return ""


def feed_embed(job):
    """A custom careers page can hide the application behind a script-only button."""
    board, _, posting = job.get("_key", "").partition("/")
    if (job.get("source") != "Greenhouse" or not re.fullmatch(r"[\w-]+", board)
            or not posting.isascii() or not posting.isdigit() or str(job.get("posting_id")) != posting
            or parse_qs(urlsplit(job["url"]).query, keep_blank_values=True).get("gh_jid") != [posting]):
        return ""
    return f"https://job-boards.greenhouse.io/embed/job_app?for={board}&token={posting}"


def page_state(page, response):
    if response and response.status in (404, 410):
        return CLOSED
    if not response or response.status >= 400:
        return RETRY
    if block_reason(page):
        return BLOCKED
    if GONE.search(page.locator("body").inner_text(timeout=3000)):
        return CLOSED


def check_website(job, *, open_page=browser_page):
    if job.get("status") == "Closed":
        return CLOSED
    if job.get("status") == "Needs recheck":
        return Website("Could not check", "Refresh jobs to check whether this opening is still listed.")
    try:
        url = web_link(job["url"])
        with open_page() as page:
            page.route("**/*", lambda r: r.fallback() if r.request.method in {"GET", "HEAD"} else r.abort())
            hosted = candidate(job, url)
            if not hosted:
                response = page.goto(url, wait_until="domcontentloaded", timeout=20000)
                if state := page_state(page, response):
                    return state
                # Allow a client-rendered application button or iframe to appear.
                links = page.locator("a[href],iframe[src]")
                for _ in range(6):
                    urls = links.evaluate_all("els => els.map(e => e.href || e.src)")
                    matches = {u for link in [page.url, *urls] if (u := candidate(job, link))}
                    if matches:
                        break
                    page.wait_for_timeout(400)
                if state := page_state(page, response):
                    return state
                if not matches and (embed := feed_embed(job)):
                    matches.add(embed)
                if len(matches) != 1:
                    return UNSUPPORTED
                hosted = matches.pop()
            form = HostedForm(page, job, form_url=hosted)
            response = page.goto(hosted, wait_until="domcontentloaded", timeout=20000)
            if state := page_state(page, response):
                if state == BLOCKED:
                    return Website(state.status, block_reason(page) or state.message, assisted_url=hosted)
                return state
            if not form.destination(page.url):
                return RETRY
            try:
                page.locator(FORMS[form.platform]).first.wait_for(state="visible", timeout=5000)
            except TimeoutError:
                return page_state(page, response) or RETRY
            try:
                controls = form.inspect()
            except ValueError as exc:
                if reason := block_reason(page):
                    return Website(BLOCKED.status, reason, assisted_url=hosted)
                return RETRY if "did not load" in str(exc) else UNSUPPORTED
            if not any(i["label"].strip(" *✱") for _, i in controls):
                return UNSUPPORTED
            return Website("Supported", "JobYukti can read this application form.", hosted)
    except (Error, OSError, ValueError):
        return RETRY
