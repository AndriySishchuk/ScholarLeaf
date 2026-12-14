import base64
from pathlib import Path
from html.parser import HTMLParser
import requests
import streamlit as st
import pg8000.native
import pandas as pd
import plotly.express as px

BASE_DIR = Path(__file__).parent
LOGO_FILE = next((str(BASE_DIR / f"logo.{ext}") for ext in ("png", "jpg", "jpeg", "webp") if (BASE_DIR / f"logo.{ext}").exists()), None)

st.set_page_config(
    page_title="ScholarLeaf — Реєстр наукових журналів",
    page_icon=LOGO_FILE,
    layout="wide",
    initial_sidebar_state="expanded"
)

from settings import DB_CONFIG

RU_EXCLUDE_SQL = """
    COALESCE(p.country, '') != 'RU'
    AND j.title NOT ILIKE '%Российск%'
    AND j.title NOT ILIKE '%Амурск%'
    AND j.title NOT ILIKE '%Московск%'
    AND j.title NOT ILIKE '%Сибирск%'
    AND j.title NOT ILIKE '%Вестник%'
    AND j.title NOT ILIKE '%Известия%'
"""

COUNTRY_NAMES = {
    "AE": "ОАЕ", "AF": "Афганістан", "AR": "Аргентина", "AT": "Австрія",
    "AU": "Австралія", "AZ": "Азербайджан", "BA": "Боснія і Герцеговина",
    "BD": "Бангладеш", "BE": "Бельгія", "BG": "Болгарія", "BR": "Бразилія",
    "BY": "Білорусь", "CA": "Канада", "CH": "Швейцарія", "CL": "Чилі",
    "CN": "Китай", "CO": "Колумбія", "CR": "Коста-Рика", "CU": "Куба",
    "CZ": "Чехія", "DE": "Німеччина", "DK": "Данія", "DZ": "Алжир",
    "EC": "Еквадор", "EE": "Естонія", "EG": "Єгипет", "ES": "Іспанія",
    "ET": "Ефіопія", "FI": "Фінляндія", "FR": "Франція",
    "GB": "Велика Британія", "GE": "Грузія", "GR": "Греція", "HK": "Гонконг",
    "HR": "Хорватія", "HU": "Угорщина", "ID": "Індонезія", "IE": "Ірландія",
    "IL": "Ізраїль", "IN": "Індія", "IQ": "Ірак", "IR": "Іран",
    "IS": "Ісландія", "IT": "Італія", "JO": "Йорданія", "JP": "Японія",
    "KE": "Кенія", "KG": "Киргизстан", "KR": "Південна Корея",
    "KZ": "Казахстан", "LT": "Литва", "LU": "Люксембург", "LV": "Латвія",
    "LY": "Лівія", "MA": "Марокко", "MD": "Молдова", "ME": "Чорногорія",
    "MK": "Північна Македонія", "MX": "Мексика", "MY": "Малайзія",
    "NG": "Нігерія", "NL": "Нідерланди", "NO": "Норвегія",
    "NZ": "Нова Зеландія", "PE": "Перу", "PH": "Філіппіни", "PK": "Пакистан",
    "PL": "Польща", "PT": "Португалія", "RO": "Румунія", "RS": "Сербія",
    "SA": "Саудівська Аравія", "SE": "Швеція", "SG": "Сінгапур",
    "SI": "Словенія", "SK": "Словаччина", "TH": "Таїланд", "TN": "Туніс",
    "TR": "Туреччина", "TW": "Тайвань", "UA": "Україна", "US": "США",
    "UY": "Уругвай", "UZ": "Узбекистан", "VE": "Венесуела", "VN": "В'єтнам",
    "ZA": "ПАР"
}

class BlockExtractor(HTMLParser):
    def __init__(self, target_id):
        super().__init__()
        self.target_id = target_id
        self.depth = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if self.depth > 0:
            self.depth += 1
            self.parts.append(self.get_starttag_text())
        elif dict(attrs).get("id") == self.target_id:
            self.depth = 1
            self.parts.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if self.depth > 0:
            self.parts.append(f"</{tag}>")
            self.depth -= 1

    def handle_data(self, data):
        if self.depth > 0:
            self.parts.append(data)

def get_logo_uri():
    if LOGO_FILE:
        p = Path(LOGO_FILE)
        ext = p.suffix.lstrip(".")
        mime = "jpeg" if ext in ("jpg", "jpeg") else ext
        return f"data:image/{mime};base64,{base64.b64encode(p.read_bytes()).decode()}"
    return ""

def get_html_block(filename, block_id):
    path = BASE_DIR / filename
    if not path.exists():
        return ""
    parser = BlockExtractor(block_id)
    parser.feed(path.read_text(encoding="utf-8"))
    return "".join(parser.parts).replace("{{LOGO}}", get_logo_uri())

def read_text(filename):
    path = BASE_DIR / filename
    return path.read_text(encoding="utf-8") if path.exists() else ""

def query_db(sql, **params):
    con = pg8000.native.Connection(**DB_CONFIG)
    try:
        return con.run(sql, **params)
    finally:
        con.close()

@st.cache_data(ttl=300)
def get_filters_data():
    countries = [r[0] for r in query_db("SELECT DISTINCT country FROM publishers WHERE country IS NOT NULL AND country != 'RU' ORDER BY country;")]
    countries.sort(key=lambda c: COUNTRY_NAMES.get(c, c))
    categories = [r[0] for r in query_db("SELECT DISTINCT name FROM categories ORDER BY name;")]
    return countries, categories

def style_fig(fig):
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(t=10, b=10, l=10, r=10))
    return fig

def make_url(row):
    if pd.notna(row["website_url"]) and str(row["website_url"]).strip():
        return str(row["website_url"]).strip()
    if pd.notna(row["doaj_id"]) and str(row["doaj_id"]).strip():
        return f"https://doaj.org/toc/{str(row['doaj_id']).strip()}"
    return "https://doaj.org"

st.markdown(f"<style>{read_text('style.css')}</style>", unsafe_allow_html=True)

if "saved_journals" not in st.session_state:
    st.session_state.saved_journals = []

with st.sidebar:
    st.markdown(get_html_block("layout.html", "sidebar-brand"), unsafe_allow_html=True)
    page = st.radio(
        "Навігація",
        ["Пошук та реєстр журналів", "Візуалізація та аналітика", "Обрані та перевірка ISSN"],
        label_visibility="collapsed"
    )

if page == "Пошук та реєстр журналів":
    query_db("ALTER TABLE journals ADD COLUMN IF NOT EXISTS website_url TEXT;")
    counts = query_db(f"""
        SELECT
            (SELECT COUNT(*) FROM journals j LEFT JOIN publishers p ON j.publisher_id = p.id WHERE {RU_EXCLUDE_SQL}),
            (SELECT COUNT(*) FROM publishers WHERE COALESCE(country, '') != 'RU'),
            (SELECT COUNT(*) FROM categories);
    """)[0]

    m1, m2, m3 = st.columns(3)
    m1.metric("Журналів у реєстрі", counts[0])
    m2.metric("Видавництв", counts[1])
    m3.metric("Наукових категорій", counts[2])

    st.markdown("---")
    all_countries, all_categories = get_filters_data()

    c1, c2, c3 = st.columns([3, 1.3, 1.1])
    search_text = c1.text_input("Пошук", placeholder="Назва журналу, видавництво або ISSN...", label_visibility="collapsed")
    sort_by = c2.selectbox("Сортування", ["Назва (А → Я)", "Назва (Я → А)", "Найновіші", "За країною"], label_visibility="collapsed")

    with c3.popover("Фільтри", use_container_width=True):
        sel_countries = st.multiselect(
            "Країна видавництва:",
            all_countries,
            format_func=lambda c: COUNTRY_NAMES.get(c, c),
            placeholder="Всі країни"
        )
        sel_categories = st.multiselect("Наукова категорія:", all_categories, placeholder="Всі категорії")
        issn_type = st.radio("Формат видання:", ["Всі", "Тільки E-ISSN", "Тільки P-ISSN", "Обидва формати"])

    conditions, params = [RU_EXCLUDE_SQL], {}
    if search_text:
        conditions.append("(j.title ILIKE :q OR p.name ILIKE :q OR j.issn_p ILIKE :q OR j.issn_e ILIKE :q)")
        params["q"] = f"%{search_text}%"
    if sel_countries:
        conditions.append(f"p.country IN ({', '.join(f':c_{i}' for i in range(len(sel_countries)))})")
        params.update({f"c_{i}": v for i, v in enumerate(sel_countries)})
    if sel_categories:
        conditions.append(f"c.name IN ({', '.join(f':cat_{i}' for i in range(len(sel_categories)))})")
        params.update({f"cat_{i}": v for i, v in enumerate(sel_categories)})

    issn_filters = {
        "Тільки E-ISSN": "j.issn_e IS NOT NULL AND j.issn_p IS NULL",
        "Тільки P-ISSN": "j.issn_p IS NOT NULL AND j.issn_e IS NULL",
        "Обидва формати": "j.issn_p IS NOT NULL AND j.issn_e IS NOT NULL"
    }
    if issn_type in issn_filters:
        conditions.append(issn_filters[issn_type])

    order_map = {
        "Назва (А → Я)": "j.title ASC",
        "Назва (Я → А)": "j.title DESC",
        "Найновіші": "j.created_date DESC NULLS LAST",
        "За країною": '"Країна" ASC'
    }

    sql = f"""
        SELECT DISTINCT
            j.doaj_id, j.website_url,
            j.title AS "Назва журналу",
            COALESCE(j.issn_p, '—') AS "Print ISSN",
            COALESCE(j.issn_e, '—') AS "E-ISSN",
            COALESCE(p.name, 'Не вказано') AS "Видавництво",
            COALESCE(p.country, 'Не вказано') AS "Країна",
            COALESCE(v.categories, 'Без категорії') AS "Категорії",
            j.created_date
        FROM journals j
        LEFT JOIN publishers p ON j.publisher_id = p.id
        LEFT JOIN v_journals_full v ON j.id = v.journal_id
        LEFT JOIN journal_categories jc ON j.id = jc.journal_id
        LEFT JOIN categories c ON jc.category_id = c.id
        WHERE {' AND '.join(conditions)}
        ORDER BY {order_map[sort_by]};
    """

    rows = query_db(sql, **params)
    df = pd.DataFrame(rows, columns=["doaj_id", "website_url", "Назва журналу", "Print ISSN", "E-ISSN", "Видавництво", "Країна", "Категорії", "Дата"])

    if not df.empty:
        df["Країна"] = df["Країна"].map(lambda c: COUNTRY_NAMES.get(c, c))
        df["Посилання"] = df.apply(make_url, axis=1)
        view_df = df.drop(columns=["doaj_id", "website_url", "Дата"])

        st.dataframe(
            view_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Назва журналу": st.column_config.TextColumn("Назва журналу", width="medium"),
                "Посилання": st.column_config.LinkColumn("Сайт журналу", display_text="Перейти ↗")
            }
        )

        a1, a2, a3, a4 = st.columns([1.1, 2, 0.9, 1])
        a1.download_button("Завантажити CSV", view_df.to_csv(index=False).encode("utf-8-sig"), "doaj_journals.csv", "text/csv")
        selected_title = a2.selectbox("Журнал", df["Назва журналу"].tolist(), label_visibility="collapsed")
        selected_url = df.loc[df["Назва журналу"] == selected_title, "Посилання"].iloc[0]
        a3.link_button("Перейти на сайт", selected_url, use_container_width=True)
        if a4.button("Зберегти у список", use_container_width=True):
            if (selected_title, selected_url) not in st.session_state.saved_journals:
                st.session_state.saved_journals.append((selected_title, selected_url))
                st.rerun()
    else:
        st.warning("За вашим запитом журналів не знайдено.")

elif page == "Візуалізація та аналітика":
    palette = ["#1b5e20", "#2e7d32", "#388e3c", "#43a047", "#4caf50", "#66bb6a", "#81c784", "#a5d6a7", "#c8e6c9", "#e8f5e9"]
    g1, g2 = st.columns(2)

    with g1:
        st.subheader("Топ 10 країн за кількістю журналів")
        df_c = pd.DataFrame(query_db(f"""
            SELECT COALESCE(p.country, 'Не вказано'), COUNT(j.id)
            FROM journals j LEFT JOIN publishers p ON j.publisher_id = p.id
            WHERE {RU_EXCLUDE_SQL}
            GROUP BY 1 ORDER BY 2 DESC LIMIT 10;
        """), columns=["Країна", "Кількість"])
        if not df_c.empty:
            df_c["Країна"] = df_c["Країна"].map(lambda c: COUNTRY_NAMES.get(c, c))
            st.plotly_chart(style_fig(px.pie(df_c, names="Країна", values="Кількість", hole=0.45, color_discrete_sequence=palette)), use_container_width=True)

    with g2:
        st.subheader("Топ 12 наукових напрямків")
        df_cat = pd.DataFrame(query_db(f"""
            SELECT c.name, COUNT(jc.journal_id)
            FROM categories c
            JOIN journal_categories jc ON c.id = jc.category_id
            JOIN journals j ON jc.journal_id = j.id
            LEFT JOIN publishers p ON j.publisher_id = p.id
            WHERE {RU_EXCLUDE_SQL}
            GROUP BY 1 ORDER BY 2 DESC LIMIT 12;
        """), columns=["Категорія", "Кількість"])
        if not df_cat.empty:
            fig = px.bar(df_cat, x="Кількість", y="Категорія", orientation="h", color="Кількість", color_continuous_scale="Greens")
            fig.update_layout(yaxis={"categoryorder": "total ascending"})
            st.plotly_chart(style_fig(fig), use_container_width=True)

    st.markdown("---")
    g3, g4 = st.columns(2)

    with g3:
        st.subheader("Розподіл за форматом видання (ISSN)")
        df_issn = pd.DataFrame(query_db(f"""
            SELECT CASE
                WHEN j.issn_p IS NOT NULL AND j.issn_e IS NOT NULL THEN 'Друкований + Електронний'
                WHEN j.issn_e IS NOT NULL THEN 'Тільки Електронний (E-ISSN)'
                WHEN j.issn_p IS NOT NULL THEN 'Тільки Друкований (P-ISSN)'
                ELSE 'Без ISSN'
            END, COUNT(*)
            FROM journals j
            LEFT JOIN publishers p ON j.publisher_id = p.id
            WHERE {RU_EXCLUDE_SQL}
            GROUP BY 1;
        """), columns=["Формат", "Кількість"])
        if not df_issn.empty:
            fig = px.bar(df_issn, x="Формат", y="Кількість", color="Формат", text_auto=True, color_discrete_sequence=palette[::2])
            fig.update_layout(showlegend=False)
            st.plotly_chart(style_fig(fig), use_container_width=True)

    with g4:
        st.subheader("Топ 10 найбільших видавництв")
        df_pub = pd.DataFrame(query_db(f"""
            SELECT p.name, COUNT(j.id)
            FROM publishers p JOIN journals j ON p.id = j.publisher_id
            WHERE {RU_EXCLUDE_SQL}
            GROUP BY 1 ORDER BY 2 DESC LIMIT 10;
        """), columns=["Видавництво", "Кількість журналів"])
        if not df_pub.empty:
            fig = px.bar(df_pub, x="Кількість журналів", y="Видавництво", orientation="h", text_auto=True, color_discrete_sequence=["#2e7d32"])
            fig.update_layout(yaxis={"categoryorder": "total ascending"})
            st.plotly_chart(style_fig(fig), use_container_width=True)

elif page == "Обрані та перевірка ISSN":
    t1, t2 = st.columns(2)

    with t1:
        st.subheader("Перевірка журналу за ISSN")
        check_issn = st.text_input("Введіть ISSN або точну назву для верифікації:")
        if st.button("Перевірити наявність у DOAJ") and check_issn.strip():
            q_val = check_issn.strip()
            found = query_db(f"""
                SELECT j.title, COALESCE(j.issn_e, j.issn_p, '—'), COALESCE(p.name, '—'), COALESCE(p.country, '—'), COALESCE(v.categories, '—'), j.doaj_id, j.website_url
                FROM journals j
                LEFT JOIN publishers p ON j.publisher_id = p.id
                LEFT JOIN v_journals_full v ON j.id = v.journal_id
                WHERE {RU_EXCLUDE_SQL}
                  AND (j.issn_p ILIKE :q OR j.issn_e ILIKE :q OR j.title ILIKE :q);
            """, q=f"%{q_val}%")

            if found:
                st.success("Журнал знайдено у локальному кеші реєстру DOAJ:")
                for title, issn, pub, country, cats, doaj_id, site in found:
                    url = site or (f"https://doaj.org/toc/{doaj_id}" if doaj_id else "https://doaj.org")
                    country_full = COUNTRY_NAMES.get(country, country)
                    st.info(f"**{title}** | ISSN: {issn} | Видавець: {pub} ({country_full}) | Категорії: {cats}\n\n[Відкрити сайт журналу ↗]({url})")
            else:
                with st.spinner("Немає в локальній базі. Пошук у глобальному реєстрі DOAJ (20 000+ видань)..."):
                    try:
                        resp = requests.get(f"https://doaj.org/api/v4/search/journals/{q_val}?pageSize=5", timeout=6)
                        api_results = resp.json().get("results", []) if resp.status_code == 200 else []
                    except Exception:
                        api_results = []

                valid_api = [r for r in api_results if r.get("bibjson", {}).get("publisher", {}).get("country") != "RU"]

                if valid_api:
                    st.success("Журнал підтверджено у глобальному реєстрі DOAJ:")
                    for item in valid_api:
                        bib = item.get("bibjson", {})
                        title = bib.get("title", "Без назви")
                        issn = bib.get("eissn") or bib.get("pissn") or "—"
                        pub_info = bib.get("publisher", {})
                        pub = pub_info.get("name", "—")
                        country_full = COUNTRY_NAMES.get(pub_info.get("country"), pub_info.get("country", "—"))
                        cats = ", ".join(s.get("term") for s in bib.get("subject", []) if s.get("term")) or "—"
                        links = bib.get("ref", {}).get("journal") or f"https://doaj.org/toc/{item.get('id')}"
                        st.info(f"**{title}** | ISSN: {issn} | Видавець: {pub} ({country_full}) | Категорії: {cats}\n\n[Відкрити сайт журналу ↗]({links})")
                else:
                    st.error("Журнал не знайдено ні в локальній базі, ні в глобальному реєстрі")

    with t2:
        st.subheader("Обрані журнали для публікації")
        if st.session_state.saved_journals:
            for idx, (title, url) in enumerate(st.session_state.saved_journals, 1):
                st.markdown(f"{idx}. [**{title}**]({url})")
            if st.button("Очистити список"):
                st.session_state.saved_journals = []
                st.rerun()
        else:
            st.info("Оберіть журнал на головній сторінці та натисніть <Зберегти у список>.")
