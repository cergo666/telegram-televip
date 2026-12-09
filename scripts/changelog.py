#!/usr/bin/env python3
"""Build a bilingual changelog asset and GitHub release notes."""

import argparse
import json
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

from check import MODULE_REPO, TELEGRAM_URL, run

BETA_FEED = "https://t.me/s/TAndroidBeta"
GOOGLE_BATCH_URL = "https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl=auto&tl=ru"
YANDEX_BATCH_URL = "https://translate.yandex.net/api/v1/tr.json/translate"
RELEASE_VERBS = {
    "add": "Added", "fix": "Fixed", "update": "Updated", "remove": "Removed",
    "harden": "Improved the reliability of", "improve": "Improved", "resolve": "Resolved",
    "prevent": "Prevented", "enable": "Enabled", "allow": "Allowed", "support": "Added support for",
    "preserve": "Preserved", "restore": "Restored", "make": "Made", "unify": "Unified",
    "block": "Blocked", "clear": "Cleared", "embed": "Embedded", "unlock": "Unlocked",
    "isolate": "Isolated", "send": "Sent", "sync": "Synced",
}
TECHNICAL_NAMES = re.compile(
    r"(?<![\w.])(?:[A-Za-z]\w*(?:[./][A-Za-z]\w*)+|"
    r"[A-Za-z0-9]+(?:_[A-Za-z0-9]+)+|[a-z]+[A-Z]\w*|[A-Z][a-z]+[A-Z]\w*|"
    r"[A-Z][A-Z0-9]+)(?!\w)"
)
GROUP_NAMES = {
    "Features": "Новые возможности",
    "Bug Fixes": "Исправления",
    "Other Changes": "Другие изменения",
}
MAX_ITEMS = 60


class TelegramPosts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.posts = []
        self.post = ""
        self.depth = 0
        self.text = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "data-post" in values:
            self.post = values["data-post"]
        if tag == "div":
            if self.depth:
                self.depth += 1
            elif "tgme_widget_message_text" in values.get("class", "").split():
                self.depth = 1
                self.text = []
        elif tag == "br" and self.depth:
            self.text.append("\n")

    def handle_startendtag(self, tag, attrs):
        if tag == "br":
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag == "div" and self.depth:
            self.depth -= 1
            if not self.depth:
                self.posts.append((self.post, "".join(self.text)))

    def handle_data(self, data):
        if self.depth:
            self.text.append(data)


def group(english, russian, items):
    return {"title": {"en": english, "ru": russian}, "items": [{"en": item} for item in items]}


def telegram_section(version, code):
    section = {"component": "telegram", "version": version, "source": TELEGRAM_URL, "groups": []}
    # Telegram encodes the distribution variant in the last manifest digit.
    build_numbers = {code, code // 10}
    for url in (BETA_FEED, f"{BETA_FEED}?q={code // 10}"):
        try:
            feed = run("curl", "-fsSL", "--max-time", "15", "--max-filesize", "2000000", url)
        except subprocess.CalledProcessError:
            print("Telegram Beta feed unavailable.")
            continue

        parser = TelegramPosts()
        parser.feed(feed)
        for post, message in reversed(parser.posts):
            if not re.fullmatch(r"TAndroidBeta/\d+", post, re.IGNORECASE):
                continue
            lines = message.strip().splitlines()
            if not lines:
                continue
            header = re.fullmatch(r"(\d+(?:\.\d+)+)\s*\((\d+)\)", lines[0].strip())
            if not header or header[1] != version or int(header[2]) not in build_numbers:
                continue
            items = [re.sub(r"^\s*[-•–]\s*", "", line).strip() for line in lines[1:] if line.strip()]
            if items:
                section["source"] = f"https://t.me/{post}"
                section["groups"].append(group("From the official Android Beta channel",
                                               "Из официального канала Android Beta",
                                               [item[:600] for item in items[:MAX_ITEMS]]))
                return section
    return section


def module_section(tag):
    release = json.loads(run("gh", "api", f"repos/{MODULE_REPO}/releases/tags/{tag}"))
    section = {"component": "televip", "version": tag,
               "source": f"https://github.com/{MODULE_REPO}/releases/tag/{tag}", "groups": []}
    current = group("Release notes", "Заметки к релизу", [])
    count = 0
    for line in (release.get("body") or "").splitlines():
        line = line.strip()
        if not line or line.startswith("**Full Changelog**"):
            continue
        if heading := re.fullmatch(r"#{1,6}\s+(.+)", line):
            if current["items"]:
                section["groups"].append(current)
            title = heading[1]
            current = group(title[:100], GROUP_NAMES.get(title, title)[:100], [])
            continue
        line = re.sub(r"^[-*•]\s+", "", line)
        line = re.sub(r"\s*\(`[0-9a-f]{7,40}`\)$", "", line)
        line = re.sub(r"!?\[([^\]]+)\]\(https?://[^)]+\)", r"\1", line)
        line = line.replace("**", "").replace("`", "").strip()
        if line:
            current["items"].append({"en": line[:600]})
            count += 1
            if count == MAX_ITEMS:
                break
    if current["items"]:
        section["groups"].append(current)
    return section


def prepare_text(source):
    text = re.sub(r"^[a-z][a-z0-9-]*:\s+", "", source)
    verb, space, rest = text.partition(" ")
    if verb.lower() in RELEASE_VERBS:
        text = RELEASE_VERBS[verb.lower()] + space + rest
    text = re.sub(r"\bchangelogs?\b", "release notes", text, flags=re.IGNORECASE)
    text = re.sub(r"\bupdater\b", "update mechanism", text, flags=re.IGNORECASE)

    prefix = "XKV"
    while prefix in text.upper():
        prefix += "X"
    names = {}

    def mask(match):
        placeholder = f"{prefix}{len(names)}X"
        names[placeholder] = match[0]
        return placeholder

    return TECHNICAL_NAMES.sub(mask, text), names


def post_translation(url, field, texts):
    data = urlencode([(field, text) for text in texts]).encode()
    request = Request(url, data=data, headers={
        "User-Agent": "Mozilla/5.0",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    })
    with urlopen(request, timeout=12) as response:
        return json.load(response)


def translate_yandex(texts):
    query = urlencode({"id": f"{uuid4().hex}-0-0", "srv": "android", "lang": "ru"})
    result = post_translation(f"{YANDEX_BATCH_URL}?{query}", "text", texts)
    if result["code"] != 200:
        raise ValueError(f"Yandex response code {result['code']}")
    return result["text"]


def translate_google(texts):
    result = post_translation(GOOGLE_BATCH_URL, "q", texts)
    if not isinstance(result, list):
        raise ValueError("Unexpected Google response")
    if len(texts) == 1 and result and isinstance(result[0], str):
        return result[:1]
    return [entry[0] if isinstance(entry, list) and entry else entry for entry in result]


def translate_batch(items):
    pending = [(item, *prepare_text(item["en"])) for item in items]
    for name, provider in (("Yandex Translate", translate_yandex), ("Google Translate", translate_google)):
        if not pending:
            return
        try:
            translations = provider([source for _, source, _ in pending])
            if not isinstance(translations, list) or len(translations) != len(pending):
                raise ValueError("Unexpected translation item count")
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"{name}: translation unavailable ({error}).")
            continue

        remaining = []
        for (item, source, names), translation in zip(pending, translations, strict=True):
            text = " ".join(translation.split()) if isinstance(translation, str) else ""
            if re.search(r"[А-Яа-яЁё]", text) and all(text.count(token) == 1 for token in names):
                for token, technical_name in names.items():
                    text = text.replace(token, technical_name)
                if len(text) <= 700:
                    item["ru"] = text
                    continue
            remaining.append((item, source, names))
        pending = remaining
    if pending:
        print(f"Keeping the original text for {len(pending)} changelog entries.")


def translate(sections):
    reviewed = json.loads(Path("changelogs/reviewed.json").read_text())
    for section in sections:
        key = f"{section['component']}:{section['version']}"
        corrections = reviewed.get(key, {})
        pending = []
        for block in section["groups"]:
            for item in block["items"]:
                if item["en"] in corrections:
                    item["ru"] = corrections[item["en"]]
                else:
                    pending.append(item)
        # Each source item is limited to 600 characters. Keep batches under 4,500.
        for offset in range(0, len(pending), 7):
            translate_batch(pending[offset:offset + 7])


def markdown(changelog):
    def plain(text):
        return re.sub(r"([\\`*_{}\[\]<>|])", r"\\\1", text)

    lines = []
    for language, header in (("ru", "Что изменилось"), ("en", "Changelog")):
        lines.extend([f"## {header}", ""])
        for section in changelog["sections"]:
            component = section["component"]
            names = {"telegram": "Telegram Web", "televip": "TeleVip Next",
                     "build": "Сборка" if language == "ru" else "Build"}
            name = names[component]
            lines.extend([f"### {name} {section['version']}".rstrip(), ""])
            if not section["groups"]:
                lines.append("Заметки к этой версии не опубликованы в проверенных источниках."
                             if language == "ru" else "No notes found for this version.")
            for block in section["groups"]:
                title = block["title"].get(language)
                if title:
                    lines.extend([f"**{plain(title)}**", ""])
                lines.extend(f"- {plain(item.get(language) or item['en'])}" for item in block["items"])
                lines.append("")
            if section.get("source"):
                label = "Источник" if language == "ru" else "Source"
                lines.extend([f"[{label}]({section['source']})", ""])
    return "\n".join(lines).rstrip() + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--initial", action="store_true", help="Include both components.")
    args = parser.parse_args()
    directory = Path("build")
    info = json.loads((directory / "build-info.json").read_text())
    sections = []
    if args.initial or info.get("first_parallel") or info["telegram_changed"]:
        sections.append(telegram_section(info["telegram_version"], info["telegram_code"]))
    if args.initial or info.get("first_parallel") or info["module_changed"]:
        sections.append(module_section(info["module_tag"]))
    translate(sections)
    if info.get("client_changed"):
        sections.append({
            "component": "build",
            "version": "",
            "groups": [{"title": {}, "items": [
                {"ru": "Обновление скачивается в приложении с индикатором прогресса. После проверки APK открывается системный установщик.",
                 "en": "Updates download inside the app with a progress bar. The Android installer opens after APK verification."},
                {"ru": "Добавлены иконки в настройках обновления и ссылки на репозиторий сборки в разделах «Инструменты» и «О модуле».",
                 "en": "Added icons to update settings and build repository links in Tools and About."},
                {"ru": "В имени APK теперь указан номер сборки.",
                 "en": "APK filenames now include the build number."},
            ]}],
        })
    changelog = {
        "tag": f"build-{info['version_code']}",
        "telegram_version": info["telegram_version"],
        "module_tag": info["module_tag"],
        "sections": sections,
    }
    (directory / "changelog.json").write_text(json.dumps(changelog, ensure_ascii=False, indent=2) + "\n")
    (directory / "changelog.md").write_text(markdown(changelog))


if __name__ == "__main__":
    main()
