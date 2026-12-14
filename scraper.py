import time
import requests
import pg8000.native
from datetime import datetime

from settings import DB_CONFIG


def get_db_connection():
    return pg8000.native.Connection(**DB_CONFIG)


def get_or_create_publisher(con, name, country):
    if not name:
        return None
    res = con.run("SELECT id FROM publishers WHERE name = :name;", name=name)
    if res:
        return res[0][0]
    res = con.run(
        "INSERT INTO publishers (name, country) VALUES (:name, :country) RETURNING id;",
        name=name, country=country
    )
    return res[0][0]


def get_or_create_category(con, name):
    if not name:
        return None
    res = con.run("SELECT id FROM categories WHERE name = :name;", name=name)
    if res:
        return res[0][0]
    res = con.run(
        "INSERT INTO categories (name) VALUES (:name) RETURNING id;",
        name=name
    )
    return res[0][0]


def run_scraper(pages=10, page_size=100):
    print("Підключення до бази даних")
    con = get_db_connection()
    total_saved = 0

    for page in range(1, pages + 1):
        url = f"https://doaj.org/api/v4/search/journals/*?page={page}&pageSize={page_size}&sort=created_date:desc"
        print(f"Отримання сторінки {page}")

        response = requests.get(url)
        if response.status_code != 200:
            print(f"Помилка запиту: {response.status_code}")
            continue

        results = response.json().get("results", [])

        for item in results:
            doaj_id = item.get("id")
            bib = item.get("bibjson", {})
            title = bib.get("title")

            if not title:
                continue

            pub_info = bib.get("publisher", {})
            pub_name = pub_info.get("name")
            pub_country = pub_info.get("country")
            publisher_id = get_or_create_publisher(con, pub_name, pub_country)

            pissn = bib.get("pissn")
            eissn = bib.get("eissn")
            created_str = item.get("created_date")
            created_date = None
            if created_str:
                try:
                    created_date = datetime.strptime(created_str, "%Y-%m-%dT%H:%M:%SZ")
                except ValueError:
                    pass

            res = con.run("""
                INSERT INTO journals (doaj_id, title, issn_p, issn_e, publisher_id, created_date)
                VALUES (:doaj_id, :title, :pissn, :eissn, :pub_id, :created_date)
                ON CONFLICT (doaj_id) DO NOTHING
                RETURNING id;
            """, doaj_id=doaj_id, title=title, pissn=pissn, eissn=eissn, pub_id=publisher_id, created_date=created_date)

            if not res:
                continue

            journal_id = res[0][0]
            total_saved += 1

            for sub in bib.get("subject", []):
                cat_name = sub.get("term")
                if cat_name:
                    cat_id = get_or_create_category(con, cat_name)
                    con.run("""
                        INSERT INTO journal_categories (journal_id, category_id)
                        VALUES (:journal_id, :category_id)
                        ON CONFLICT DO NOTHING;
                    """, journal_id=journal_id, category_id=cat_id)

        print(f"Сторінку {page} успішно оброблено")
        time.sleep(0.5)

    con.close()
    print(f"\nУ базу завантажено {total_saved} нових журналів")


if __name__ == "__main__":
    run_scraper(pages=10, page_size=100)
