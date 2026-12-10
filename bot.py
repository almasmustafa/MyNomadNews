import html
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

SITE = "https://nomadkz.su/"
SEEN_FILE = Path("seen.json")
ARTICLE = re.compile(r"\?a=(\d+-\d{12})$")


def parse(page):
    """Возвращает {id статьи: (заголовок, ссылка)} с главной страницы."""
    soup = BeautifulSoup(page, "html.parser")
    items = {}
    for a in soup.find_all("a", href=True):
        match = ARTICLE.search(a["href"])
        title = a.get_text(" ", strip=True)
        if match and title:
            items[match.group(1)] = (title, urljoin(SITE, a["href"]))
    return items


def send(title, url):
    api = f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/sendMessage"
    data = {
        "chat_id": os.environ["CHANNEL_ID"],
        "text": f'<b>{html.escape(title)}</b>\n\n<a href="{html.escape(url)}">Читать на nomadkz.su</a>',
        "parse_mode": "HTML",
    }
    for _ in range(3):
        r = requests.post(api, data=data, timeout=30)
        if r.status_code == 429:  # слишком часто: ждём, сколько просит Telegram
            time.sleep(r.json()["parameters"]["retry_after"] + 1)
            continue
        if not r.ok:
            raise RuntimeError(f"Telegram: {r.status_code} {r.text}")
        return
    raise RuntimeError("Telegram: превышен лимит отправки")


def save(seen):
    SEEN_FILE.write_text(json.dumps(sorted(seen)), encoding="utf-8")


def main():
    r = requests.get(SITE, headers={"User-Agent": "NomadLinksBot/1.0"}, timeout=30)
    r.raise_for_status()
    items = parse(r.content)
    if not items:
        raise RuntimeError("Статьи не найдены: возможно, изменилась вёрстка сайта")

    # Первый запуск: запоминаем текущие статьи, чтобы не заспамить канал
    if not SEEN_FILE.exists():
        save(items)
        print(f"Первый запуск: запомнил {len(items)} статей")
        return

    seen = set(json.loads(SEEN_FILE.read_text(encoding="utf-8")))
    new = sorted(set(items) - seen, key=lambda i: i.split("-")[1])  # старые первыми
    for article_id in new:
        send(*items[article_id])
        seen.add(article_id)
        save(seen)
        time.sleep(3)
    print(f"Опубликовано: {len(new)}")


if __name__ == "__main__":
    main()
