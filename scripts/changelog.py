#!/usr/bin/env python3
"""Build a bilingual changelog asset and GitHub release notes."""

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from check import MODULE_REPO, TELEGRAM_URL, run

BETA_FEED = "https://t.me/s/TAndroidBeta"
MODEL_URL = "https://argos-net.com/v1/translate-en_ru-1_9.argosmodel"
MODEL_SHA256 = "591d743ae103752b88ffc38785c50421320f4eff93c8967e0d3d2e14d4e27811"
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


def translate(sections):
    reviewed = json.loads(Path("changelogs/reviewed.json").read_text())
    items = []
    for section in sections:
        key = f"{section['component']}:{section['version']}"
        corrections = reviewed.get(key, {})
        for block in section["groups"]:
            for item in block["items"]:
                if item["en"] in corrections:
                    item["ru"] = corrections[item["en"]]
                else:
                    items.append(item)
    if not items:
        return
    try:
        import ctranslate2
        import sentencepiece

        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            archive = folder / "en-ru.argosmodel"
            subprocess.run(["curl", "-fsSL", "--retry", "1", "--max-time", "120",
                            "--max-filesize", "230000000", MODEL_URL, "-o", str(archive)], check=True)
            with archive.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != MODEL_SHA256:
                    raise ValueError("Unexpected translation model checksum")
            with ZipFile(archive) as model:
                model.extractall(folder)
            package = folder / "translate-en_ru-1_9"
            tokenizer = sentencepiece.SentencePieceProcessor(
                model_file=str(package / "sentencepiece.model"))
            translator = ctranslate2.Translator(str(package / "model"), device="cpu",
                                                intra_threads=2)
            tokens = tokenizer.encode([item["en"] for item in items], out_type=str)
            results = translator.translate_batch(tokens, max_batch_size=16, beam_size=4)
            for item, result in zip(items, results, strict=True):
                translated = tokenizer.decode(result.hypotheses[0]).strip()
                if re.search(r"[А-Яа-яЁё]", translated):
                    item["ru"] = translated[:700]
    except (ImportError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print(f"Russian translation unavailable. Keeping original notes. {error}")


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
                {"ru": "Окно обновления показывает русский или английский по языку системы.",
                 "en": "The update dialog displays Russian or English based on the system language."},
                {"ru": "Кнопки установки и отмены видны на небольших экранах.",
                 "en": "The download and cancel buttons remain visible on small screens."},
                {"ru": "В релизе остались APK с версиями Telegram и TeleVip в именах.",
                 "en": "Release APK filenames include the Telegram and TeleVip versions."},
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
