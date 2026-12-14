"""Retrieve air quality observations and summaries from CouchDB."""

import argparse
import json
from urllib.parse import urlencode

from setup import publication, request


# Each range includes the start ID and excludes the end ID.
# The third value is the last date that must be published.
RANGES = {
    "week": ("h:Dongsi:2016-12-16T00", "h:Dongsi:2016-12-23T00", "2016-12-22"),
    "daily": ("d:2016-12-01:", "d:2017-03-01:", "2017-02-28"),
    "monthly": ("m:2013-03:", "m:2017-03:", "2017-02-28"),
}


def read_range(start, end):
    """ Function used to retrieve documents from the start ID up to, but excluding, the end ID."""

    # Format the document IDs as JSON before encoding the URL.
    parameters = {
        "startkey": json.dumps(start),
        "endkey": json.dumps(end),
        "inclusive_end": "false",
        "include_docs": "true"
    }

    path = "_all_docs?" + urlencode(parameters)
    response = request("GET", path)

    # Extract the documents from CouchDB's response.
    documents = []

    for row in response["rows"]:
        documents.append(row["doc"])

    return documents


def query(name):
    """ Functions used for running a query only when all required dates have been published."""

    marker = publication()
    published_date = marker["through"]

    # Retrieve a single hourly observation at Dongsi.
    if name == "point":

        if published_date < "2016-12-19":
            raise ValueError("This hour is not yet published")

        document = request("GET", "h:Dongsi:2016-12-19T23")

        return [document]

    # Check the required date for a weekly, daily or monthly query.
    start, end, required_date = RANGES[name]

    if published_date < required_date:

        if not published_date:
            published_date = "no date"

        raise ValueError(
            f"Data required through {required_date}, published through {published_date}"
        )

    return read_range(start, end)


def main():
    """ Function used to read the command-line options and display the query results."""

    # Accept a query name and an optional flag to display all results.
    query_names = ["point"] + list(RANGES.keys())

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("name", choices=query_names)
    parser.add_argument("--all", action="store_true", help="print every result")

    args = parser.parse_args()

    # Show the total count and preview the first three records by default.
    records = query(args.name)

    print(f"{len(records)} rows")

    if args.all:
        displayed_records = records
    else:
        displayed_records = records[:3]

    # Hide CouchDB's revision number in the printed output.
    for record in displayed_records:
        record.pop("_rev", None)
        print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()