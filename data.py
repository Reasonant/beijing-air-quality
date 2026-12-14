"""Read, validate and summarize the Beijing air quality dataset."""

import calendar
import csv
import hashlib
import io
import math
from itertools import islice
from datetime import datetime, date, timedelta
from pathlib import Path
from zipfile import ZipFile


# Expected SHA-256 checksum of the original dataset
SHA256 = "d1b9261c54132f04c374f762f1e5e512af19f95c95fd6bfa1e8ac7e927e3b0b8"

# Expected monitoring stations
STATIONS = [
    "Aotizhongxin",
    "Changping",
    "Dingling",
    "Dongsi",
    "Guanyuan",
    "Gucheng",
    "Huairou",
    "Nongzhanguan",
    "Shunyi",
    "Tiantan",
    "Wanliu",
    "Wanshouxigong"
]

# Expected date range of the dataset
FIRST = date(2013, 3, 1)
LAST = date(2017, 2, 28)

# Locate the ZIP archive in the same directory as data.py
ARCHIVE_PATH = Path(__file__).with_name("stations.zip")


def archive(path=ARCHIVE_PATH):
    """ Function used to verify the integrity of the ZIP archive and open it for reading."""

    # Calculate the SHA-256 checksum of the archive
    archive_bytes = path.read_bytes()
    hash_object = hashlib.sha256(archive_bytes)
    calculated_hash = hash_object.hexdigest()

    # Compare the calculated checksum with the expected checksum
    if calculated_hash != SHA256:
        raise ValueError("Unexpected UCI archive. Check the source before importing.")

    return ZipFile(path)


def observation(row):
    """ Function used to convert a single CSV row into a validated air quality document."""

    # Extract the date and hour and create a datetime object
    year = int(row["year"])
    month = int(row["month"])
    day = int(row["day"])
    hour = int(row["hour"])

    moment = datetime(year, month, day, hour)

    # Create a unique identifier for the hourly observation
    station = row["station"]
    timestamp = moment.isoformat(timespec="hours")
    document_id = f"h:{station}:{timestamp}"

    doc = {
        "_id": document_id,
        "station": station,
        "time": timestamp
    }

    # Exclude the original row number and fields already processed
    excluded_fields = ("No", "station", "year", "month", "day", "hour")

    for field, value in row.items():

        if field in excluded_fields:
            continue

        # Preserve missing measurements and textual wind directions
        if value in ("NA", ""):
            doc[field] = None

        elif field == "wd":
            doc[field] = value

        # Convert numerical measurements and reject non-finite values
        else:
            doc[field] = float(value)

            if not math.isfinite(doc[field]):
                raise ValueError(f"Invalid {field} in {doc['_id']}")

    return doc


def check_day(rows, station, day):
    """ Function used to check that a station has all 24 hourly observations in the correct order."""

    # Generate the expected document IDs for all 24 hours
    expected = []

    for hour in range(24):
        document_id = f"h:{station}:{day}T{hour:02}"
        expected.append(document_id)

    # Extract the actual document IDs from the observations
    actual = []

    for row in rows:
        actual.append(row["_id"])

    # Compare the actual document IDs with the expected ones
    if actual != expected:
        raise ValueError(f"Missing, duplicate or out-of-order hour at {station} on {day}")


def read_days():
    """ Function used to read and validate hourly observations from all stations one day at a time."""

    # Open the ZIP archive and retrieve its entries
    with archive() as source:
        readers = {}
        entries = source.namelist()
        sorted_entries = sorted(entries)

        # Extract station names and create a CSV reader for each station
        for name in sorted_entries:

            if name.endswith(".csv"):

                filename = Path(name).name
                parts = filename.split("_")
                station = parts[2]

                binary_file = source.open(name)
                text_file = io.TextIOWrapper(binary_file, encoding="utf-8-sig")
                csv_reader = csv.DictReader(text_file)

                readers[station] = csv_reader

        # Verify that all expected monitoring stations are present
        actual_stations = sorted(readers.keys())

        if actual_stations != STATIONS:
            raise ValueError("Expected the twelve Beijing station files")

        # Process the dataset one day at a time
        day = FIRST

        while day <= LAST:

            records = []

            # Read and transform 24 hourly observations from each station
            for station, reader in readers.items():

                rows = []

                for row in islice(reader, 24):
                    doc = observation(row)
                    rows.append(doc)

                # Validate the station's observations and add them to the daily batch
                check_day(rows, station, day.isoformat())
                records.extend(rows)

            # Deliver the completed daily batch and advance to the next day
            yield day, records
            day += timedelta(days=1)

        # Ensure that no additional observations exist after the final date
        for reader in readers.values():

            extra_row = next(reader, None)

            if extra_row is not None:
                raise ValueError("Unexpected rows after February 2017")


def summarize(rows, period):
    """ Function used to calculate daily or monthly statistics for PM2.5 and PM10."""

    station = rows[0]["station"]

    # Determine whether the summary is monthly or daily
    if len(period) == 7:
        monthly = True
        kind = "m"

        year, month = period.split("-")
        days = calendar.monthrange(int(year), int(month))[1]

    else:
        monthly = False
        kind = "d"
        days = 1

    # Create the initial summary document
    document_id = f"{kind}:{period}:{station}"

    result = {
        "_id": document_id,
        "station": station,
        "period": period,
        "expected": days * 24
    }

    # Calculate statistics separately for each pollutant
    for field in ("PM2.5", "PM10"):

        if monthly:

            # Combine the daily sums and valid measurement counts
            total = 0
            count = 0

            for row in rows:
                total += row[field]["sum"]
                count += row[field]["count"]

        else:

            # Collect valid hourly measurements for the current day
            values = []

            for row in rows:

                if row[field] is not None:
                    values.append(row[field])

            total = sum(values)
            count = len(values)

        # Calculate the mean only when valid measurements exist
        if count > 0:
            mean = total / count
        else:
            mean = None

        # Store the calculated statistics in the summary document
        result[field] = {
            "sum": total,
            "count": count,
            "mean": mean
        }

    return result