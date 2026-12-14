import urllib.request
import json
import pg8000.native

from settings import DB_CONFIG

con = pg8000.native.Connection(**DB_CONFIG)
con.run("ALTER TABLE journals ADD COLUMN IF NOT EXISTS website_url TEXT;")

rows = con.run("SELECT id, doaj_id FROM journals WHERE website_url IS NULL AND doaj_id IS NOT NULL;")
print(f"Журналів для оновлення: {len(rows)}")

updated = 0
for j_id, doaj_id in rows:
    try:
        url = f"https://doaj.org/api/journals/{doaj_id}"
        req = urllib.request.urlopen(url, timeout=10)
        data = json.loads(req.read().decode("utf-8"))
        site_url = data.get("bibjson", {}).get("ref", {}).get("journal")
        if site_url:
            con.run("UPDATE journals SET website_url = :url WHERE id = :id;", url=site_url, id=j_id)
            updated += 1
    except Exception:
        pass

con.close()
print(f"Успішно оновлено прямих посилань: {updated}")
