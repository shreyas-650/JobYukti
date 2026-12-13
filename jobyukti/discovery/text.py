"""Preserve paragraph and bullet boundaries in published job descriptions."""
import re
from html import unescape
from html.parser import HTMLParser


class PostingText(HTMLParser):
    blocks = {"p", "br", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "tr", "section"}

    def __init__(self):
        super().__init__()
        self.chunks = []

    def handle_starttag(self, tag, attrs):
        if tag in self.blocks:
            self.chunks.append("\n")

    def handle_endtag(self, tag):
        if tag in self.blocks:
            self.chunks.append("\n")

    def handle_data(self, data):
        self.chunks.append(data)


def posting_text(markup):
    markup = markup or ""
    if not re.search(r"<[a-z][^>]*>", markup, re.I):
        markup = unescape(markup)
    parser = PostingText()
    parser.feed(markup)
    parser.close()
    return "\n".join(line for raw in "".join(parser.chunks).splitlines() if (line := " ".join(raw.split())))


def lever_text(row):
    def section(name):
        return posting_text(row.get(name)) or (row.get(name + "Plain") or "").strip()

    chunks = [section("opening"), section("descriptionBody")]
    summary = section("description")
    if summary and all(part in summary for part in chunks if part):
        chunks = [summary]
    elif summary and summary not in "\n".join(chunks):
        chunks.append(summary)
    for item in row.get("lists") or []:
        chunks.extend([posting_text(item.get("text")), posting_text(item.get("content"))])
    pay = row.get("salaryRange") or {}
    if pay:
        chunks.append("Salary: " + " ".join(str(pay.get(k, "")) for k in ("min", "max", "currency", "interval")))
    chunks.extend([section("salaryDescription"), section("additional")])
    return "\n".join(dict.fromkeys(chunk for chunk in chunks if chunk))


def description(job):
    return job.get("full_text") or job.get("description") or ""
