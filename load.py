"""Load air quality data into CouchDB and publish verified dates."""

import time
from datetime import timedelta
from http.client import IncompleteRead
from urllib.error import HTTPError

from data import LAST, read_days, summarize
from setup import publication, request, setup


def missing_docs(docs):
    """Function used to return missing documents and reject changes to existing ones."""

    # Ask CouchDB for the documents in this batch.
    pending = {}

    for doc in docs:
        pending[doc["_id"]] = doc

    document_ids = list(pending.keys())
    result = request("POST", "_all_docs?include_docs=true", {"keys": document_ids})

    # Ignore CouchDB's revision number when comparing document contents.
    for row in result["rows"]:
        saved = row.get("doc")

        if saved is None:
            continue

        saved.pop("_rev", None)
        document_id = saved["_id"]

        if saved != pending[document_id]:
            raise ValueError(f"Different content at {document_id}. Check the source.")

        del pending[document_id]

    return list(pending.values())


def save_batch(docs):
    """Function used to save a batch and verify its contents."""

    retryable_errors = (408, 429, 500, 502, 503, 504)
    retry_delays = [1, 2, 4]

    for attempt in range(4):
        try:
            # A previous attempt may have saved part of the batch.
            missing = missing_docs(docs)

            if not missing:
                return

            results = request("POST", "_bulk_docs", {"docs": missing})

            # Check conflicts by reading back the stored documents.
            for result in results:
                if result.get("ok"):
                    continue

                if result.get("error") != "conflict":
                    raise RuntimeError(f"Write failed: {result}")

            remaining = missing_docs(docs)

            if not remaining:
                return

        except HTTPError as error:
            if error.code not in retryable_errors:
                raise

        except (OSError, IncompleteRead):
            # The connection may have failed after CouchDB saved the data.
            pass

        if attempt < 3:
            time.sleep(retry_delays[attempt])

    first_id = docs[0]["_id"]
    raise RuntimeError(f"Could not verify batch starting at {first_id}. Rerun the load.")


def save_all(docs):
    """Function used to save documents in batches."""

    batch_size = 1000

    for start in range(0, len(docs), batch_size):
        end = start + batch_size
        batch = docs[start:end]
        save_batch(batch)


def publish(day):
    """ Function used to update the publication date only when it moves forward."""

    marker = publication()
    verified_date = day.isoformat()

    if verified_date > marker["through"]:
        marker["through"] = verified_date
        request("PUT", "published", marker)


def group_by_station(rows):
    """ Function used to collect each station's records in a separate list."""

    groups = {}

    for row in rows:
        station = row["station"]

        if station not in groups:
            groups[station] = []

        groups[station].append(row)

    return groups


def daily_summaries(day, rows):
    """Function used to ceate one daily summary per station from hourly observations."""

    groups = group_by_station(rows)
    summaries = []

    for observations in groups.values():
        summary = summarize(observations, day.isoformat())
        summaries.append(summary)

    return summaries


def monthly_summaries(days):
    """ Function used to create one monthly summary per station from daily summaries."""

    groups = group_by_station(days)
    summaries = []

    for station_days in groups.values():

        # Extract YYYY-MM from the first daily summary's date.
        first_date = station_days[0]["period"]
        month = first_date[:7]

        summary = summarize(station_days, month)
        summaries.append(summary)

    return summaries


def deliver_last_day(rows, previous_days, stop=None):
    """ Function used to load the final day and complete February's monthly summaries."""

    # The recovery test can stop after the first 144 of 288 observations.
    save_batch(rows[:144])

    if stop == "half":
        return

    # The second test interruption occurs after saving the daily summaries.
    save_batch(rows[144:])

    today = daily_summaries(LAST, rows)
    save_batch(today)

    if stop == "daily":
        return

    # Complete the month before publishing the final date.
    all_days = previous_days + today
    summaries = monthly_summaries(all_days)

    save_batch(summaries)
    publish(LAST)


def load_history():
    """ Function used to load historical data and set aside the final day's observations."""

    setup()

    hourly_records = []
    daily_records = []

    for day, rows in read_days():

        # Reserve 28 February 2017 for the simulated daily delivery.
        if day == LAST:
            final_rows = rows
            continue

        hourly_records.extend(rows)

        today = daily_summaries(day, rows)
        daily_records.extend(today)

        # Save at month-end and on the day before the final delivery.
        tomorrow = day + timedelta(days=1)

        month_complete = tomorrow.day == 1
        history_complete = tomorrow == LAST

        if month_complete or history_complete:
            save_all(hourly_records)
            save_all(daily_records)

            # Keep February's daily summaries until the last day arrives.
            if month_complete:
                summaries = monthly_summaries(daily_records)
                save_all(summaries)
                daily_records = []

            hourly_records = []

            publish(day)
            print("Verified through", day)

    return final_rows, daily_records


def load():
    """ Function used to load the history first, then process the final daily delivery."""

    final_rows, previous_days = load_history()

    deliver_last_day(final_rows, previous_days)

    print("Verified through", LAST)


if __name__ == "__main__":
    load()