"""
Run one of the example queries in queries.sql and print the result.

    python run_query.py 2     (runs Query 2)
"""
import sqlite3
import sys

import pandas as pd

import history


# Split queries.sql into a list of queries. Each query starts with a "-- Query N:" comment.
def read_queries(path="queries.sql"):
    with open(path, encoding="utf-8") as file:
        text = file.read()
    parts = text.split("-- Query ")[1:]   # part 0 is the header comment
    return ["-- Query " + part for part in parts]


if __name__ == "__main__":
    number = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    query = read_queries()[number - 1]
    print(query.strip().splitlines()[0])  # the title line
    connection = sqlite3.connect(history.DB_PATH)
    pd.set_option("display.width", 200)
    print(pd.read_sql_query(query, connection).to_string(index=False))
    connection.close()
