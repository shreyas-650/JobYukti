"""Inspect and fill hosted applications in a fresh browser. No clicks during preview."""
import base64
import hashlib
import json
import os
import re
from contextlib import contextmanager
from urllib.parse import urlsplit

from playwright.sync_api import Error, sync_playwright

from jobyukti.profile.model import CONTACT_FIELDS
from jobyukti.matching.form_answers import (
    CHOICES, MULTIPLE, contact_field, experience_scope, form_facts, manual_only, range_answer,
    selection_valid, semantic_answer, sensitive_question,
)

HOSTS = {
    "Greenhouse": {"boards.greenhouse.io", "job-boards.greenhouse.io", "job-boards.eu.greenhouse.io"},
    "Lever": {"jobs.lever.co", "jobs.eu.lever.co"},
}
FORMS = {"Greenhouse": "form#application_form, form#application-form, form.application--form",
         "Lever": "form#application-form, form.application-form"}
SUBMIT = re.compile(r"^(?:submit application|submit my application|submit)$", re.I)
SUCCESS = re.compile(r"^(?:thank you for applying(?:[!.]| to .+)?|application (?:successfully )?(?:submitted|received)[!.]?|your application (?:was|has been) (?:submitted|received)(?: successfully)?[!.]?)$", re.I)


def norm(label):
    return " ".join(label.strip(" \n\t*:✱").casefold().split())


def target(job):
    url = urlsplit(job["url"])
    platform = next((p for p, hosts in HOSTS.items() if url.hostname in hosts), None)
    if not platform or url.scheme != "https" or url.netloc != url.hostname:
        raise ValueError("Open this unsupported employer form manually.")
    pattern = (r"/([\w-]+)/jobs/(\d+)/?" if platform == "Greenhouse"
               else r"/([\w-]+)/([a-zA-Z0-9-]+)(?:/apply)?/?")
    match = re.fullmatch(pattern, url.path)
    if not match:
        raise ValueError("Unrecognized posting address.")
    board, posting = match.groups()
    if job.get("source") in HOSTS and (job["source"] != platform or str(job["posting_id"]) != posting):
        raise ValueError("The saved posting and application address differ.")
    saved_board = job.get("_key", "").partition("/")[0]
    if saved_board and saved_board != "manual" and saved_board.casefold() != board.casefold():
        raise ValueError("The employer board does not match the saved listing.")
    path = f"/{board}/jobs/{posting}" if platform == "Greenhouse" else f"/{board}/{posting}/apply"
    return platform, f"https://{url.hostname}{path}"


def resolve(label, kind, profile, options=(), *, employer="", minimum=1, maximum=None, section=""):
    name = norm(label)
    if not name or manual_only(label, options, employer, section):
        return None, ""
    if kind == "file":
        resume = profile["resume"]
        if resume and name in {"resume", "résumé", "resume/cv", "resume / cv", "cv", "attach resume"}:
            return "resume." + resume["format"], "profile.json → attached resume"
        return None, ""
    facts = form_facts(profile)
    if kind in CHOICES:
        key = "Choice: " + label
        if key in profile["facts"]:
            saved = profile["facts"][key]
            selected = saved["selected"]
            if (key not in facts or saved["multiple"] != (kind in MULTIPLE)
                    or sorted(saved["options"]) != sorted(options)
                    or not selection_valid(options, selected, kind in MULTIPLE, minimum, maximum)):
                return None, ""
            return (selected if kind in MULTIPLE else selected[0]), "profile.json → " + key
        if kind in MULTIPLE or kind == "checkbox":
            return None, ""
        if "experience" in name:
            return range_answer(label, facts, options)
        # Legacy free text has no record of which choices the user saw.
        facts = {k: v for k, v in facts.items() if not k.startswith("Form: ")}
    if contact := contact_field(label):
        value, source = semantic_answer(label, facts, options)
        if contact == "Portfolio URL" and value and re.search(
                r"(?:^|\.)(?:github\.com|linkedin\.com)$",
                (urlsplit(value if "://" in value else "//" + value).hostname or "").lower()):
            return None, ""
        return value, source
    if "experience" in name and kind not in CHOICES:
        # A numeric experience input needs both a scope and explicit units.
        if not experience_scope(label):
            return None, ""
    candidates = []
    for field, value in facts.items():
        if field not in CONTACT_FIELDS and field.casefold() == name and name != "graduation year":
            candidates.append((value, "profile.json → " + field))
    answer, source = semantic_answer(label, facts, options)
    if answer is not None:
        candidates.append((answer, source))
    if candidates and len({v for v, _ in candidates}) == 1:
        return candidates[0]
    return None, ""


@contextmanager
def browser_page(*, visible=False):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not visible, channel="msedge" if os.name == "nt" else "chromium")
        try:
            context = browser.new_context(service_workers="block")
            yield context.new_page()
        finally:
            browser.close()


CONTROLS = "input:not([type=hidden]):not([type=submit]):not([type=button]), textarea, select"
DESCRIBE = r"""el => {
 const refs = (node,attr) => (node?.getAttribute(attr)||'').split(/\s+/).filter(Boolean)
     .map(id=>document.getElementById(id)).filter(Boolean);
 const described = [...refs(el,'aria-describedby'), ...refs(el,'aria-errormessage')];
 const ignored = 'input,select,textarea,button,svg,script,style,small,option,[role=alert],[role=status],'+
   '[role=listbox],[aria-live],[hidden],[aria-hidden=true],.application-field,.dropdown-container,'+
   '[class*=help i],[class*=hint i],[class*=instruction i],[class*=error i],[class*=tooltip i],[class*=description i]';
 const text = n => {
   if(!n || described.includes(n) || n.matches(ignored)) return '';
   const copy = n.cloneNode(true);
   copy.querySelectorAll(ignored).forEach(e=>e.remove());
   copy.querySelectorAll('[id]').forEach(e=>{if(described.some(d=>d.id===e.id)) e.remove()});
   return copy.textContent.replace(/\s+/g,' ').trim();
 };
 const group = el.closest('fieldset, [role=group], [role=radiogroup], .application-question');
 const multi = ['checkbox','radio'].includes(el.type);
 const titles = el.closest('.application-question')?.querySelectorAll('.application-label');
 const primary = !multi && titles?.length === 1 && titles[0];
 const labels = Array.from(el.labels || [], n=>text(n.querySelector('.application-label') || n));
 const referenced = refs(el,'aria-labelledby').map(text).filter(Boolean);
 const visible = [...new Set(labels.filter(Boolean))];
 const candidates = [text(primary || null),...visible,...referenced,el.getAttribute('aria-label')].filter(Boolean);
 const distinct = new Set(candidates.map(s=>s.replace(/[*✱]|\(required\)/ig,'').trim().toLowerCase()));
 const original = distinct.size === 1 ? candidates[0] : '';
 // Stay within this form and section. A later heading ends the preceding section.
 const headings = [];
 for(let child=el;child && child!==el.form;child=child.parentElement) {
   if(child.matches('fieldset,section,[role=group],[role=region]')) {
     headings.push(text(child.querySelector(':scope > legend')), child.getAttribute('aria-label'),
                   ...refs(child,'aria-labelledby').map(text));
   }
   if(child.matches('[class*=eeoc i],[class*=demographic i],[class*=self-identification i]'))
     headings.push('Demographics');
   const headingSelector='h1,h2,h3,h4,h5,h6,[role=heading],.section-title,.application-section-title,.section-header';
   for(let prev=child.previousElementSibling;prev;prev=prev.previousElementSibling) {
     if(prev.matches('section,fieldset,[role=region]')) break;
     const heading=prev.matches(headingSelector) ? prev :
         (!prev.querySelector('input,textarea,select') && prev.querySelector(headingSelector));
     if(heading) {headings.push(text(heading));break;}
   }
 }
 const section=[...new Set(headings.filter(Boolean))].join(' · ');
 const resume = el.type === 'file' && (el.id === 'resume' ||
   (el.id === 'resume-upload-input' && el.name === 'resume'));
 const upload = el.closest('.file-upload');
 const fileLabel = text(upload?.querySelector('legend, .label, .file-upload__label, .label__text'));
 const cover = el.type === 'file' && /cover[ _-]?letter/i.test([el.id, el.name, original, fileLabel].join(' '));
 let label = cover ? 'Cover letter' : resume ? 'Resume/CV' : original;
 const legend = text(group?.querySelector('legend, .application-label')) ||
   text(document.getElementById(group?.getAttribute('aria-labelledby'))) ||
   group?.getAttribute('aria-label') || el.getAttribute('description') || '';
 const context = [el.id, el.name, legend, el.placeholder].join(' ');
 if (/\b(?:website|portfolio)\b/i.test(label) &&
     /company|employer|organi[sz]ation|business|project|university|school|reference/i.test(context)) {
   label = (legend || el.name || el.id || el.placeholder) + ' · ' + label;
 }
 const type = el.tagName === 'SELECT' ? (el.multiple ? 'multiselect' : 'select') :
      el.getAttribute('role') === 'combobox' ? 'combobox' : el.type;
 const question = ['checkbox','radio'].includes(type) ? legend : '';
 const safety = [el.name,el.id,el.autocomplete,el.placeholder,legend,fileLabel,...candidates,
     ...described.filter(n=>!n.matches('[role=alert],[class*=error]')).map(n=>n.textContent)].filter(Boolean).join(' ');
 return {label, section, safety, kind:type, name:el.name, option:el.value,
   question, groupId:question && group ? Array.from(el.form.querySelectorAll('fieldset, [role=group], [role=radiogroup], .application-question')).indexOf(group) : -1,
   minChoices:group?.getAttribute('data-min-selections') || el.getAttribute('data-min-selections'),
   maxChoices:group?.getAttribute('data-max-selections') || el.getAttribute('data-max-selections'),
   required:el.required || el.getAttribute('aria-required')==='true' || /[*✱]|\(required\)/i.test([original, question, fileLabel].join(' '))
     || (el.type === 'file' && upload?.getAttribute('aria-required') === 'true')
     || (['radio','checkbox'].includes(type) && group?.getAttribute('aria-required') === 'true'),
   options:el.options ? Array.from(el.options).filter(o=>!o.disabled && o.value).map(o=>[o.label,o.value]) : [],
   constraints:['min','max','pattern','maxlength','accept','multiple'].map(k=>el.getAttribute(k))};
}"""


def inspect_form(form):
    for attempt in range(3):
        try:
            return read_controls(form)
        except Error as exc:
            if "not attached" not in str(exc) or attempt == 2:
                raise


def read_controls(form):
    fields = []
    for control in form.locator(CONTROLS).element_handles():
        if control.evaluate("""e => e.matches('input[aria-hidden=true][tabindex="-1"][class*="requiredInput"]')
                && !!e.parentElement.querySelector('[role=combobox]')"""):
            continue
        info = control.evaluate(DESCRIBE)
        info["sensitive"] = sensitive_question(info.pop("safety"), section=info["section"])
        if control.is_disabled() or (not control.is_visible() and info["kind"] != "file"):
            continue
        fields.append((control, info))
    return fields


def block_reason(page):
    login = page.get_by_text(re.compile(r"^(?:sign in|log in) to (?:continue|apply)$", re.I))
    application = page.locator(", ".join(FORMS.values())).filter(visible=True)
    if not application.count() and (page.locator("input[type=password]").filter(visible=True).count()
                                    or login.filter(visible=True).count()):
        return "The employer is showing a login screen."
    prompt = page.get_by_text(re.compile(r"^verify (?:that )?you are human$", re.I))
    if prompt.filter(visible=True).count():
        return "The employer is showing a human verification."
    for node in page.locator("iframe[src*='captcha' i], iframe[title*='captcha' i], [data-sitekey], iframe[src*='challenges.cloudflare.com']").all():
        if node.is_visible() and node.evaluate("""e => !e.closest('.grecaptcha-badge') &&
          e.getAttribute('data-size') !== 'invisible' && e.checkVisibility({opacityProperty:true,visibilityProperty:true})
          && (e.tagName === 'IFRAME' || !!e.innerText.trim())"""):
            return "The employer is showing a human verification."
    return ""


def challenge(page):
    return bool(block_reason(page))


def fingerprint(fields):
    return hashlib.sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def selected_text(control):
    return control.evaluate("""e => {
      const box=e.closest('[class*="value-container"],[class*="ValueContainer"],[class*="-ValueContainer"]');
      return box?.querySelector('[class*="single-value"],[class*="singleValue"]')?.textContent.trim() || '';
    }""")


def choice_pattern(label, value):
    suffix = r"(?:\s+\+\d{1,4})?" if contact_field(label) == "Country" else ""
    return re.compile("^" + re.escape(value) + suffix + "$", re.I)


def option_labels(field):
    return [o[0] if isinstance(o, (list, tuple)) else o for o in field.get("options", [])]


def protected_field(field):
    """Use saved metadata too, including on previews made before sensitivity flags existed."""
    return bool(field.get("sensitive") or sensitive_question(
        field.get("label", ""), option_labels(field), field.get("section", ""))
        or sensitive_question(field.get("name") or "") or sensitive_question(field.get("source") or ""))


def resolve_field(field, profile):
    if field.get("legacy") or field.get("manual") or protected_field(field):
        return None, ""
    return resolve(field["label"], field["kind"], profile, option_labels(field),
                   minimum=field.get("minimum", 1), maximum=field.get("maximum"))


def answer_digest(kind, value, profile):
    content = profile["resume"]["content"] if kind == "file" else value
    if isinstance(content, list):
        content = json.dumps(content)
    return hashlib.sha256(content.encode()).hexdigest()


def preview_field(field, profile, refreshed):
    """Rebuild a local draft without claiming we verified a value in the browser."""
    label, kind = field["label"], field["kind"]
    options = option_labels(field)
    value, source = resolve_field(field, profile)
    if value is None:
        state = "Missing answer" if field["required"] else "Optional question"
    elif field.get("failed_answer") and field["failed_answer"] == answer_digest(kind, value, profile):
        state = "Autofill failed"
    elif options and kind in {"radio", "select", "combobox"} and sum(
            bool(choice_pattern(label, value).fullmatch(o.strip())) for o in options) != 1:
        state = "Autofill failed"
    elif refreshed:
        state = "From profile"
    elif field.get("source") and field.get("value") == value:
        state = "Filled"
    else:
        state = "Autofill failed"
    result = dict(field, state=state, value=value, source=source)
    if kind == "file" and norm(label) == "attach":
        result["label"] = "Additional attachment"
    if refreshed:
        for key in ("uploaded", "digest", "dial_code"):
            result.pop(key, None)
    return result


def resume_upload(req, raw):
    if not raw or req.method != "POST" or req.url != "https://grnhse-prod-jben-us-west-2.s3.us-west-2.amazonaws.com/":
        return False
    body = req.post_data_buffer or b""
    return (req.headers.get("content-type", "").startswith("multipart/form-data;")
            and b'name="x-amz-signature"' in body and b'name="policy"' in body
            and b'name="file"' in body and raw in body)


def same_input(kind, actual, expected):
    if kind == "tel":
        return re.sub(r"[\s().-]", "", actual) == re.sub(r"[\s().-]", "", expected)
    return actual == expected


def checkbox_limits(info, label, count):
    numbers = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
    minimum, maximum = int(info["minChoices"] or 1), int(info["maxChoices"] or count)
    for match in re.finditer(r"\b(at least|at most|up to|exactly|select|choose|pick)\s+"
                             r"(\d+|one|two|three|four|five)\b", label.lower()):
        rule, token = match.groups()
        n = int(token) if token.isdigit() else numbers[token]
        if rule not in {"at most", "up to"}:
            minimum = max(minimum, n)
        if rule != "at least":
            maximum = min(maximum, n)
    return minimum, maximum


def same_group(info, other):
    if other["kind"] != info["kind"] or info["groupId"] != other["groupId"]:
        return False
    if info["kind"] == "checkbox" and info["question"] and info["groupId"] >= 0:
        return True
    return bool(info["name"]) and other["name"] == info["name"]


def dropdown_options(page, control):
    control.click()
    try:
        for _ in range(10):
            menu_id = control.get_attribute("aria-controls") or ""
            if menu_id:
                break
            page.wait_for_timeout(60)
        if not re.fullmatch(r"[\w:-]+", menu_id):
            return []
        options = page.locator(f'[id="{menu_id}"][role=listbox]').get_by_role("option", disabled=False)
        try:
            options.first.wait_for(state="visible", timeout=1800)
        except Error:
            return []
        names = options.all_inner_texts()
        page.wait_for_timeout(100)
        return [text.strip() for text in names] if names == options.all_inner_texts() else []
    finally:
        control.press("Escape")


class HostedForm:
    def __init__(self, page, job):
        self.page = page
        self.platform, self.url = target(job)
        self.employer = job.get("employer", "")
        self.armed = False
        self.manual = False
        self.before_send = None
        self.send_error = None
        self.sent = False
        self.accepted = False
        self.blocked_write = False
        self.on_form = False
        self.fields = []
        self.upload_bytes = None
        self.upload_request = None
        self.upload_ok = False
        page.set_default_timeout(5000)
        page.context.route("**/*", self.guard)
        page.on("response", self.response)

    def destination(self, url):
        origin, dest = urlsplit(self.url), urlsplit(url)
        return dest.scheme == "https" and dest.netloc in HOSTS[self.platform] and dest.path.rstrip("/") == origin.path

    def post_target(self, url):
        if self.destination(url):
            return True
        dest = urlsplit(url)
        path = urlsplit(self.url).path.split("/")
        return (self.platform == "Greenhouse" and dest.scheme == "https" and
                dest.netloc in {"job-boards-api.greenhouse.io", "job-boards-api.eu.greenhouse.io"} and
                dest.path.rstrip("/") == f"/v1/boards/{path[1]}/jobs/{path[3]}")

    def guard(self, route):
        req = route.request
        if self.manual:
            if req.method == "POST" and self.post_target(req.url):
                return self.reserve_and_send(route)
            return route.fallback()
        if req.method in {"GET", "HEAD", "OPTIONS"}:
            if self.on_form and req.is_navigation_request() and req.frame == self.page.main_frame:
                if not self.sent or urlsplit(req.url).netloc not in HOSTS[self.platform]:
                    self.blocked_write = True
                    return route.abort()
            return route.fallback()
        endpoint = urlsplit(req.url)
        if self.platform == "Greenhouse" and self.upload_request is None and resume_upload(req, self.upload_bytes):
            self.upload_request = req
            return route.fallback()
        if req.method == "POST" and endpoint.scheme == "https" and (
                (endpoint.netloc == urlsplit(self.url).netloc and endpoint.path.startswith("/cdn-cgi/challenge-platform/"))
                or endpoint.hostname in {"api.hcaptcha.com", "api2.hcaptcha.com", "newassets.hcaptcha.com"}
                or (endpoint.hostname in {"www.google.com", "www.recaptcha.net"} and endpoint.path.startswith("/recaptcha/"))):
            return route.fallback()  # Let the provider perform its own verification.
        if self.armed and req.method == "POST" and self.post_target(req.url):
            return self.reserve_and_send(route)
        # No form POST, autosave, or attachment transfer can submit during preview.
        dest = urlsplit(req.url)
        if (self.post_target(req.url) or dest.netloc in HOSTS[self.platform]
                or re.search(r"upload|attachments?|resumes?", dest.path, re.I)):
            self.blocked_write = True
        route.abort()

    def reserve_and_send(self, route):
        if self.sent or self.before_send is None or self.send_error:
            return route.abort()
        try:
            self.before_send()
        except (ValueError, OSError, KeyError) as exc:
            self.send_error = exc
            return route.abort()
        self.sent = True
        return route.fallback()

    def response(self, response):
        if response.request == self.upload_request:
            self.upload_ok = response.ok
        if self.sent and response.request.method == "POST" and self.post_target(response.url):
            self.accepted = 200 <= response.status < 400

    def prepare(self, profile, *, assisted=False):
        response = self.page.goto(self.url, wait_until="commit", timeout=30000)
        if not response or response.status >= 400:
            raise ValueError("The employer form is unavailable or access is restricted.")
        if reason := block_reason(self.page):
            raise ValueError(reason)
        form = self.page.locator(FORMS[self.platform])
        form.first.wait_for(state="visible", timeout=15000)
        if self.platform == "Greenhouse" and form.evaluate("f => f.matches('.application--form')"):
            # Reacquire controls after hydration, before entering personal information.
            self.page.wait_for_timeout(1000)
            # A city lookup has no options until the user types. Never use it
            # to decide if the rest of the application has finished loading.
            menus = form.locator('input[role=combobox][aria-autocomplete=list]:not([type=search]):not([aria-label="Country" i])')
            menus = menus.and_(form.get_by_role("combobox", name=re.compile(
                r"^(?!(?:location(?: \(city\))?|current location|city)\s*[*✱]?$)", re.I)))
            if menus.count() and menus.last.is_visible():
                for _ in range(20):
                    if block := block_reason(self.page):
                        raise ValueError(block)
                    if dropdown_options(self.page, menus.last):
                        break
                    self.page.wait_for_timeout(800)
                else:
                    if menus.last.get_attribute("aria-required") == "true":
                        raise ValueError("The dropdown choices did not load. Open the employer form to check them.")
            else:
                self.page.wait_for_load_state("domcontentloaded", timeout=30000)
                self.page.wait_for_timeout(1000)
        if not self.destination(self.page.url) or form.count() != 1:
            raise ValueError("Unrecognized form address or layout.")
        self.form = form
        self.form_url = self.page.url
        self.on_form = True
        action = form.evaluate("f => f.action")
        if action and not self.post_target(action):
            raise ValueError("The form uses an unrecognized submission address.")
        self.button = form.get_by_role("button", name=SUBMIT)
        controls = inspect_form(form)
        if self.button.count() != 1 or not controls:
            raise ValueError("Could not identify the fields and a single submit button.")
        if not assisted and form.locator('[role=combobox]:not(select):not(input[aria-autocomplete=list]), [contenteditable=true], iframe, [role=checkbox]:not(input), [role=radio]:not(input)').filter(visible=True).count():
            raise ValueError("This form uses an unsupported control. Review it manually.")
        if not assisted and form.locator('[role=listbox]:not(select),[aria-required=true]:not(input,select,textarea,fieldset):not(.file-upload:has(input[type=file])):not([role=group]:has(input[type=checkbox]),[role=radiogroup]:has(input[type=radio]))').filter(visible=True).count():
            raise ValueError("The form contains an unsupported question layout.")
        fields = self.fields
        seen = set()
        for control, info in controls:
            if block := block_reason(self.page):
                raise ValueError(block)
            kind = info["kind"]
            if control in seen:
                continue
            label = info["label"].strip(" *\u2731")
            if kind in {"checkbox", "radio"}:
                members = [(c, i) for c, i in controls if same_group(info, i)]
                if kind == "radio" or len(members) > 1 or (kind == "checkbox" and info["question"]):
                    if not members or (kind == "radio" and not info["name"]):
                        raise ValueError("Check the multiple-choice question on the employer form.")
                    seen.update(c for c, _ in members)
                    label = info["question"].strip(" *\u2731")
                    options = [(c, i["label"].strip(" *\u2731")) for c, i in members]
                    if kind == "checkbox":
                        kind = "checkbox_group"
            field = dict(label=label, kind=kind, required=info["required"], value=None, source="",
                         options=info["options"], constraints=info["constraints"], name=info["name"])
            fields.append(field)
            if kind == "combobox":
                choices = dropdown_options(self.page, control)
                if contact_field(label) == "Country":
                    # Dial-code menus are searchable. Inspect them without saving hundreds of entries.
                    if sensitive_question(label, [o for o in choices if not re.search(r"\s\+\d{1,4}$", o)]):
                        field["sensitive"] = True
                else:
                    field.update(options=choices, options_checked=True)
            if kind in {"radio", "checkbox_group"}:
                field.update(group=info["name"], group_id=info["groupId"], options=[o for _, o in options],
                             required=any(i["required"] for _, i in members),
                             option_ids=[i["option"] for _, i in members])
            if kind in MULTIPLE:
                field["minimum"], field["maximum"] = checkbox_limits(info, label, len(field["options"]))
            choices_text = option_labels(field)
            if (info["sensitive"] or protected_field(field)
                    or (kind in {"radio", "checkbox_group"} and any(i["sensitive"] for _, i in members))):
                field["sensitive"] = True
            if (not label or field.get("sensitive") or manual_only(label, choices_text, self.employer) or kind == "checkbox"
                    or (kind == "combobox" and not choices_text and contact_field(label) != "Country")
                    or (kind in CHOICES and (not label or len(set(choices_text)) != len(choices_text)
                                             or any(not o for o in choices_text)))):
                field["manual"] = True
            value, source = resolve_field(field, profile)
            if not label or value is None:
                if (assisted and kind not in CHOICES) or control.get_attribute('readonly') is not None:
                    continue
                if kind in {"text", "email", "tel", "url", "number", "date", "textarea", "search"}:
                    control.fill("")
                elif kind == "checkbox" and control.is_checked():
                    control.uncheck()
                elif kind in {"select", "multiselect"}:
                    control.evaluate("e => {e.selectedIndex = -1; e.dispatchEvent(new Event('change',{bubbles:true}));}")
                elif kind in {"radio", "checkbox_group"}:
                    for option, _ in options:
                        if option.is_checked():
                            option.evaluate("e => {e.checked=false; e.dispatchEvent(new Event('change',{bubbles:true}));}")
                elif kind == "combobox" and selected_text(control):
                    raise ValueError("Review this employer's preselected dropdown value.")
                continue
            # Retain a failed attempt across unrelated profile edits, without
            # storing a rejected answer as a successful fill.
            field["failed_answer"] = answer_digest(kind, value, profile)
            if kind in {"text", "email", "tel", "url", "number", "date", "textarea", "search"}:
                control.fill(value)
                ok = same_input(kind, control.input_value(), value)
            elif kind == "file":
                raw = base64.b64decode(profile["resume"]["content"])
                mime = "application/pdf" if value.endswith(".pdf") else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                hosted_resume = self.platform == "Greenhouse" and control.evaluate(
                    "e => e.matches('.application--form .file-upload #resume')")
                if hosted_resume:
                    self.upload_bytes = raw
                control.set_input_files(dict(name=value, mimeType=mime, buffer=raw))
                if hosted_resume:
                    for _ in range(100):
                        if self.upload_ok and form.locator(".file-upload").get_by_text(value, exact=True).first.is_visible():
                            break
                        self.page.wait_for_timeout(100)
                    ok = self.upload_ok and form.locator(".file-upload").get_by_text(value, exact=True).first.is_visible()
                    if ok:
                        field["uploaded"] = True
                else:
                    ok = control.evaluate("e => e.files?.length===1 && e.files[0].size") == len(raw)
                self.upload_bytes = None
                field["digest"] = hashlib.sha256(raw).hexdigest()
            elif kind == "select":
                choices = [v for name, v in info["options"] if norm(name) == norm(value)]
                ok = len(choices) == 1 and bool(choices[0]) and control.select_option(choices[0]) == choices
            elif kind == "multiselect":
                values = [v for name, v in info["options"] if name in value]
                ok = len(set(values)) == len(value) and sorted(control.select_option(values)) == sorted(values)
            elif kind == "checkbox_group":
                for option, name in options:
                    if option.is_checked() and name not in value:
                        option.uncheck()
                for option, name in options:
                    if name in value:
                        option.check()
                ok = sorted(name for option, name in options if option.is_checked()) == sorted(value)
            elif kind == "combobox":
                control.click()
                if not choices_text:
                    control.fill(value)
                box_id = control.get_attribute("aria-controls") or ""
                ok = False
                if re.fullmatch(r"[\w:-]+", box_id):
                    pattern = choice_pattern(label, value)
                    menu = self.page.locator(f'[id="{box_id}"][role=listbox]')
                    if choices_text:
                        available = menu.get_by_role("option", disabled=False)
                        available.first.wait_for(state="visible", timeout=1800)
                        if [s.strip() for s in available.all_inner_texts()] != choices_text:
                            raise ValueError("The dropdown choices changed. Please review them again.")
                    choices = (menu.get_by_role("option", name=pattern) if contact_field(label) == "Country"
                               else menu.get_by_role("option", name=value, exact=True))
                    if choices.count() == 1:
                        option_text = choices.inner_text().strip()
                        choices.click()
                        ok = bool(pattern.fullmatch(selected_text(control)))
                        if contact_field(label) == "Country" and (code := re.search(r"\+\d+$", option_text)):
                            field["dial_code"] = code[0]
                            ok = ok or selected_text(control) == code[0]
                if not ok:
                    control.fill("")
                    control.press("Escape")
            elif kind == "radio":
                choices = [c for c, name in options if norm(name) == norm(value)]
                ok = len(choices) == 1
                if ok:
                    choices[0].check()
                    ok = choices[0].is_checked()
            else:
                ok = False
            if ok and (kind == "checkbox_group" or control.evaluate("e => !e.validity || e.validity.valid")):
                field.update(value=value, source=source)
                field.pop("failed_answer")
        if reason := block_reason(self.page):
            raise ValueError(reason)
        if self.blocked_write:
            raise ValueError("The form requested a separate transfer. Check the resume attachment in the employer window.")
        current = inspect_form(form)
        if any(field.get("uploaded") for field in fields):
            controls = [(c, i) for c, i in controls if not (i["kind"] == "file" and i["label"] == "Resume/CV")]
        self.controls = controls
        for field in fields:
            if field["source"] and not self.field_matches(field, current):
                field["failed_answer"] = answer_digest(field["kind"], field["value"], profile)
                field.update(value=None, source="")
        if self.structure(controls) != self.structure(current):
            raise ValueError("The form changed while filling. Review the new fields manually.")
        return fields

    def verify_values(self):
        """Only verified answers and genuinely empty optional controls may pass."""
        controls = inspect_form(self.form)
        return (self.structure(self.controls) == self.structure(controls)
                and any(field["source"] for field in self.fields)
                and all(self.field_matches(field, controls) for field in self.fields))

    def field_matches(self, field, controls):
        if protected_field(field) and (field["required"] or field.get("source") or field.get("value") is not None):
            return False
        if field.get("uploaded"):
            return bool(field["source"]) and self.upload_ok and self.form.locator(".file-upload").get_by_text(
                field["value"], exact=True).first.is_visible()
        kind, value = field["kind"], field["value"]
        if kind == "checkbox_group":
            members = [(c, i) for c, i in controls if i["kind"] == "checkbox" and
                       i["groupId"] == field["group_id"] and
                       (field["group_id"] >= 0 or i["name"] == field["group"])]
            names = [i["label"].strip(" *\u2731") for _, i in members]
            checked = [name for name, (c, _) in zip(names, members) if c.is_checked()]
            if (names != field["options"] or field.get("failed_answer")
                    or any(c.get_attribute("aria-invalid") == "true" for c, _ in members)):
                return False
            if not field["source"]:
                return not field["required"] and not checked
            return (sorted(checked) == sorted(value) and selection_valid(
                names, checked, True, field["minimum"], field["maximum"]))
        group = [c for c, i in controls if i["kind"] == kind and i["name"] == field["name"] and
                 (kind == "radio" or i["label"].strip(" *✱") == field["label"])]
        if not field["source"]:
            if (field["required"] or field.get("failed_answer")
                    or value is not None or not group):
                return False
            if kind == "radio":
                return not any(c.is_checked() for c in group)
            if len(group) != 1:
                return False
            control = group[0]
            if kind == "checkbox":
                return not control.is_checked()
            if kind == "file":
                return control.evaluate("e => e.files.length === 0")
            if kind == "multiselect":
                return control.evaluate("e => e.selectedOptions.length === 0")
            if kind == "combobox" and selected_text(control):
                return False
            return kind in {"text", "email", "tel", "url", "number", "date", "textarea",
                            "search", "combobox", "select"} and control.input_value() == ""
        if kind == "radio":
            selection = [c.evaluate(DESCRIBE)["label"] for c in group if c.is_checked()]
            if len(selection) != 1 or norm(selection[0]) != norm(value):
                return False
            return True
        if len(group) != 1:
            return False
        control = group[0]
        if kind == "checkbox":
            ok = control.is_checked() == (value.lower() == "yes")
        elif kind == "file":
            digest = control.evaluate("""async e => {
              if(e.files.length !== 1) return '';
              const hash = await crypto.subtle.digest('SHA-256', await e.files[0].arrayBuffer());
              return Array.from(new Uint8Array(hash), b=>b.toString(16).padStart(2,'0')).join('');
            }""")
            ok = digest == field.get("digest")
        elif kind == "select":
            ok = norm(control.evaluate("e => e.selectedOptions[0]?.label || ''")) == norm(value)
        elif kind == "multiselect":
            ok = sorted(control.evaluate("e => Array.from(e.selectedOptions, o => o.label)")) == sorted(value)
        elif kind == "combobox":
            selected = selected_text(control)
            ok = bool(choice_pattern(field["label"], value).fullmatch(selected)) or selected == field.get("dial_code")
        else:
            ok = same_input(kind, control.input_value(), value)
        if not ok or not control.evaluate("e => e.validity.valid"):
            return False
        return True

    @staticmethod
    def structure(controls):
        return [{k:v for k,v in info.items() if k != "option" or info["kind"] in {"radio", "checkbox"}} for _,info in controls]

    def submit(self):
        if challenge(self.page) or not self.destination(self.page.url) or self.page.get_by_text(SUCCESS).count():
            raise ValueError("Cannot verify this application form.")
        self.armed = True
        message = self.page.get_by_text(SUCCESS).first
        try:
            self.button.click(timeout=8000)
            if not self.send_error:
                message.wait_for(state="visible", timeout=8000)
        finally:
            if self.send_error:
                raise self.send_error
        return (self.accepted and not self.form.is_visible() and
                urlsplit(self.page.url).netloc == urlsplit(self.form_url).netloc)
