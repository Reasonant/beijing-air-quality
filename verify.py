"""Check CouchDB data against the CSV files and measure query times."""

import argparse
import csv
import io
import math
import statistics
import time
from datetime import datetime
from pathlib import Path

from data import archive
from query import query, read_range
from setup import request


def check_stat(actual, values):
    """ Function used to check one pollutant's count, sum and mean."""

    # Compare the stored count and sum with the original measurements
    tolerance = 0.000001

    assert actual["count"] == len(values)
    assert abs(actual["sum"] - math.fsum(values)) <= tolerance

    # Verify the mean and handle missing measurements
    if values:
        expected_mean = statistics.fmean(values)
        assert abs(actual["mean"] - expected_mean) <= tolerance
    else:
        assert actual["mean"] is None


def clean(rows):
    """ Function used to remove CouchDB revision numbers from copies of the documents."""

    documents = []

    for row in rows:
        doc = row.copy()
        doc.pop("_rev", None)
        documents.append(doc)

    return documents


def reference_document(row, station):
    """ Function used to build the expected hourly document directly from a CSV row."""

    # Extract the date and hour from the original CSV row
    year = int(row["year"])
    month = int(row["month"])
    day = int(row["day"])
    hour = int(row["hour"])

    moment = datetime(year, month, day, hour)
    timestamp = moment.strftime("%Y-%m-%dT%H")

    # Use the filename for the ID and the CSV row for the station field
    doc = {
        "_id": f"h:{station}:{timestamp}",
        "station": row["station"],
        "time": timestamp
    }

    # Convert the remaining measurements into the expected data types
    excluded_fields = ("No", "year", "month", "day", "hour", "station")

    for field, value in row.items():

        if field in excluded_fields:
            continue

        if value in ("NA", ""):
            doc[field] = None

        elif field == "wd":
            doc[field] = value

        else:
            doc[field] = float(value)

    return doc


def check_hours(documents):
    """ Function used to compare one station's hourly documents in batches."""

    for start in range(0, len(documents), 1000):

        # Select the current batch and its document ID boundaries
        batch = documents[start:start + 1000]

        first_id = batch[0]["_id"]
        last_id = batch[-1]["_id"]

        # Move the exclusive end boundary past the last document ID
        actual = read_range(first_id, last_id + "~")

        # Compare the stored documents with the original CSV measurements
        assert clean(actual) == batch, first_id


def add_reference_values(summaries, key, doc):
    """ Function used to add one hour's measurements to a daily or monthly reference group."""

    # Create an empty reference group for a new period and station
    if key not in summaries:
        summaries[key] = {
            "expected": 0,
            "PM2.5": [],
            "PM10": []
        }

    # Count every hour, but collect only valid pollutant measurements
    group = summaries[key]
    group["expected"] += 1

    for field in ("PM2.5", "PM10"):

        if doc[field] is not None:
            group[field].append(doc[field])


def check_summaries(documents, summaries):
    """ Function used to check the order, dates, stations and statistics of all summaries."""

    # Compare the actual and expected document IDs
    actual_ids = []

    for doc in documents:
        actual_ids.append(doc["_id"])

    assert actual_ids == sorted(summaries.keys())

    # Validate each summary against the independently collected measurements
    for doc in documents:

        key = doc["_id"]
        reference = summaries[key]
        parts = key.split(":")

        assert doc["period"] == parts[1], key
        assert doc["station"] == parts[2], key
        assert doc["expected"] == reference["expected"], key

        # Verify the statistics for both pollutants
        for field in ("PM2.5", "PM10"):
            check_stat(doc[field], reference[field])


def check_source():
    """ Function used to compare stored data and all four queries with the original CSVs."""

    summaries = {}
    expected_week = []
    expected_point = []
    hourly_count = 0

    # Read each station independently from the original ZIP archive
    with archive() as source:

        for name in sorted(source.namelist()):

            if not name.endswith(".csv"):
                continue

            filename = Path(name).name
            station = filename.split("_")[2]
            documents = []

            # Read and reconstruct the expected hourly documents
            with io.TextIOWrapper(source.open(name), encoding="utf-8-sig") as file:

                for row in csv.DictReader(file):

                    doc = reference_document(row, station)
                    documents.append(doc)

                    # Build daily and monthly reference groups from hourly values
                    timestamp = doc["time"]
                    day = timestamp[:10]
                    month = timestamp[:7]

                    add_reference_values(summaries, f"d:{day}:{station}", doc)
                    add_reference_values(summaries, f"m:{month}:{station}", doc)

                    # Collect the expected results for the Dongsi queries
                    if station == "Dongsi":

                        if "2016-12-16" <= day <= "2016-12-22":
                            expected_week.append(doc)

                        if timestamp == "2016-12-19T23":
                            expected_point.append(doc)

            # Verify all hourly observations for the current station
            check_hours(documents)
            hourly_count += len(documents)

            print("Checked hourly observations at", station)

    # Retrieve the daily and monthly summaries
    daily = read_range("d:", "e:")
    monthly = query("monthly")

    # Verify the expected number of documents
    assert hourly_count == 420768
    assert len(daily) == 17532
    assert len(monthly) == 576

    # Include the publication document in the total database count
    database = request("GET", "")
    expected_count = hourly_count + len(daily) + len(monthly) + 1

    assert database["doc_count"] == expected_count

    # Verify all daily and monthly statistical calculations
    check_summaries(daily + monthly, summaries)

    # Collect the expected daily summaries for the final 90 days
    expected_daily = []

    for doc in daily:

        if doc["period"] >= "2016-12-01":
            expected_daily.append(doc)

    # Verify the remaining three stakeholder queries
    assert clean(query("week")) == expected_week
    assert clean(query("point")) == expected_point
    assert query("daily") == expected_daily

    print("Verified 420768 hourly, 17532 daily and 576 monthly records and all four reads.")


def percentile95(times):
    """ Function used to return the 95th percentile of the recorded query times."""

    sorted_times = sorted(times)
    position = math.ceil(len(times) * 0.95)

    return sorted_times[position - 1]


def benchmark():
    """ Function used to measure the first request separately from 30 repeated requests."""

    # Define each query, its expected row count and its performance target
    tests = [
        ("point", 1, 250),
        ("week", 168, 2000),
        ("daily", 1080, 2000),
        ("monthly", 576, 2000)
    ]

    print("Request  Rows  First(ms)  Median(ms)  P95(ms)  Target(ms)")

    for name, size, target in tests:

        times = []

        # Execute each query 31 times and record its duration in milliseconds
        for _ in range(31):

            start = time.perf_counter()
            result = query(name)
            elapsed = time.perf_counter() - start

            times.append(elapsed * 1000)

            assert len(result) == size

        # Separate the first execution from the remaining 30 measurements
        first = times[0]
        repeated = times[1:]

        # Calculate and display the performance statistics
        median = statistics.median(repeated)
        p95 = percentile95(repeated)

        print(name, size, round(first, 2), round(median, 2), round(p95, 2), target)


def main():
    """ Function used to run the data checks or the timing test."""

    # Read the requested verification mode
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["data", "time"])

    args = parser.parse_args()

    # Execute the selected verification process
    if args.action == "data":
        check_source()
    else:
        benchmark()


if __name__ == "__main__":
    main()