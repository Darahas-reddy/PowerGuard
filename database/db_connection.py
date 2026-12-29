import pymysql
from flask import current_app, g

def db():
    if "db" not in g:
        g.db = pymysql.connect(**current_app.config["DB"], cursorclass=pymysql.cursors.DictCursor, autocommit=False)
    return g.db

def query(sql, args=()):
    with db().cursor() as c:
        c.execute(sql, args)
        return c.fetchall()

def close(_=None):
    conn = g.pop("db", None)
    if conn:
        conn.close()  # uncommitted work is rolled back
