"""Копия всей базы Джека (Supabase, таблица plan_briefs) на мак Марии.

Зачем (2026-12-15): сетка контент-плана стёрлась, а бесплатный Supabase резервных
копий не хранит. Теперь каждый час полная копия кладётся в
~/BP-Work/03 Jack/_backups/ — план, ТЗ, банк идей, всё.

Хранение: все копии за последние 48 часов + по одной за день на 60 дней.
Запускается launchd (~/Library/LaunchAgents/com.belovedpets.jack-backup.plist).
Ручной запуск из папки code:  .venv/bin/python scripts/backup_db.py
Только чтение базы — ничего в ней не меняет.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT.parent / "_backups"


def fetch_all() -> list[dict]:
    import requests
    from models import shared_store
    sb = shared_store._supabase()
    if not sb:
        raise SystemExit("Supabase не настроен (нет .streamlit/secrets.toml)")
    url, key = sb
    rows: list[dict] = []
    off = 0
    while True:
        for attempt in range(3):
            try:
                r = requests.get(f"{url}/rest/v1/plan_briefs?select=post_id,data,updated"
                                 f"&order=post_id&offset={off}&limit=500",
                                 headers=shared_store._headers(key), timeout=60)
                if r.status_code == 200:
                    break
            except Exception:  # noqa: BLE001
                pass
            time.sleep(10)
        else:
            raise SystemExit("база не ответила 3 раза — копию не делаю")
        batch = r.json()
        rows += batch
        off += 500
        if len(batch) < 500:
            return rows


def prune(now: datetime) -> None:
    files = sorted(OUT.glob("jack-db-*.json"))
    keep_days: set[str] = set()
    for f in reversed(files):                       # от новых к старым
        try:
            ts = datetime.strptime(f.stem[len("jack-db-"):], "%Y-%m-%d_%H%M")
        except ValueError:
            continue
        age = now - ts
        day = ts.strftime("%Y-%m-%d")
        if age <= timedelta(hours=48):
            keep_days.add(day)
            continue
        if age <= timedelta(days=60) and day not in keep_days:
            keep_days.add(day)                      # самая поздняя копия дня
            continue
        f.unlink()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = fetch_all()
    plan = next((r for r in rows if r["post_id"] == "__plan_belovedpets__"), None)
    if not plan or not (plan.get("data") or {}).get("v"):
        raise SystemExit("в ответе нет плана BelovedPets — подозрительно, копию не пишу")
    now = datetime.now()
    path = OUT / f"jack-db-{now:%Y-%m-%d_%H%M}.json"
    path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    prune(now)
    days = len((plan["data"]["v"]))
    print(f"{now:%d.%m %H:%M} копия: {len(rows)} записей, план BP {days} дней → {path.name}")


if __name__ == "__main__":
    main()
