CREATE TABLE IF NOT EXISTS publishers (
 id serial PRIMARY KEY, name text NOT NULL UNIQUE, country text
);
CREATE TABLE IF NOT EXISTS categories (
 id serial PRIMARY KEY, name text NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS journals (
 id serial PRIMARY KEY, doaj_id text UNIQUE, title text NOT NULL,
 issn_p text, issn_e text, publisher_id integer REFERENCES publishers(id),
 created_date timestamp, website_url text
);
CREATE TABLE IF NOT EXISTS journal_categories (
 journal_id integer REFERENCES journals(id), category_id integer REFERENCES categories(id),
 PRIMARY KEY(journal_id, category_id)
);
CREATE OR REPLACE VIEW v_journals_full AS
 SELECT jc.journal_id, string_agg(c.name, ', ' ORDER BY c.name) AS categories
 FROM journal_categories jc JOIN categories c ON jc.category_id=c.id
 GROUP BY jc.journal_id;
