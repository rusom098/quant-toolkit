"""
Daily collector: download BTC and ETH options from Deribit, run the pipeline,
and save one snapshot per currency to data/snapshots.db.

Run it by hand:   python collector.py
GitHub Actions runs it once a day (.github/workflows/collect.yml) and commits
the updated database back to the repo.

Safe to run twice: each snapshot is saved in one transaction, and the same
(source, underlying, time) can never be stored twice.
"""
import os

import implied_pdf as pdf
import sources
import history

CURRENCIES = ["BTC", "ETH"]
METHOD = "Spline"   # smoothing method used for stored snapshots


# Download, analyse and save one currency. Returns a short text describing what happened.
def collect_one(connection, currency):
    market = sources.load_deribit(currency)
    expirations = pdf.list_expirations(market)["expiration"]
    analysis = pdf.analyze_market(market, expirations, pdf.DEFAULT_RATE, METHOD)
    snapshot_id = history.save_snapshot(connection, market, analysis, "deribit", currency)
    if snapshot_id is None:
        return f"{currency}: already saved for this time, skipped"
    passed = len(analysis["surface_days"])
    return (f"{currency}: saved snapshot {snapshot_id} (spot ${analysis['spot']:,.0f}, "
            f"{passed} of {len(analysis['results'])} expirations passed checks)")


# Collect every currency. One failing download does not stop the others.
# Returns True if at least one currency was saved without an error.
def main():
    os.makedirs(os.path.dirname(history.DB_PATH), exist_ok=True)
    connection = history.connect()
    history.create_tables(connection)
    any_success = False
    for currency in CURRENCIES:
        try:
            print(collect_one(connection, currency))
            any_success = True
        except Exception as error:  # e.g. Deribit down or rate-limiting
            print(f"{currency}: FAILED ({error})")
    print("Rows in database:", history.table_counts(connection))
    connection.close()
    return any_success


if __name__ == "__main__":
    success = main()
    raise SystemExit(0 if success else 1)  # exit code 1 makes the GitHub Action show a failure
