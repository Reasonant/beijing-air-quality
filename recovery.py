"""Test interrupted deliveries, retries and conflicting observations."""

from uuid import uuid4

import setup
from load import deliver_last_day, load_history, save_batch
from query import query
from setup import publication, request
from verify import check_source


def require_hidden():
    """ Function used to check that queries reject dates that are still incomplete."""

    for name in ("daily", "monthly"):

        try:
            query(name)

        except ValueError:
            continue

        raise AssertionError(f"{name} returned incomplete data")


def check_interruption(initial_count, added):
    """ Function used to check the document count and publication date after an interruption."""

    database = request("GET", "")
    marker = publication()

    # Verify that only the expected documents have been added
    assert database["doc_count"] == initial_count + added
    assert marker["through"] == "2017-02-27"

    # Ensure that incomplete data remains unavailable to queries
    require_hidden()

    print("Stopped after", added, "new documents. Incomplete dates stayed hidden.")


def check_conflict(original):
    """ Function used to verify that the loader rejects a changed reading with the same ID."""

    # Change a copy so the original observation stays intact
    changed = original.copy()
    changed["PM10"] = -1

    # Attempt to save the conflicting observation
    try:
        save_batch([changed])

    except ValueError as error:
        assert original["_id"] in str(error)
        print("Conflict reported:", error)

    else:
        raise AssertionError("Conflicting reading was accepted")


def recover():
    """ Function used to simulate two interruptions and verify the completed delivery."""

    # Use a separate database for each recovery test
    test_id = uuid4().hex[:12]
    setup.DATABASE = "recovery_" + test_id

    print("New test database:", setup.DATABASE)

    # Load the historical data through 27 February 2017
    final_rows, previous_days = load_history()

    database = request("GET", "")
    initial_count = database["doc_count"]

    # Count hourly, daily and monthly documents plus the publication marker
    expected_count = 420480 + 17520 + 564 + 1

    assert initial_count == expected_count

    # First interruption: stop halfway through the final day's observations
    deliver_last_day(final_rows, previous_days, stop="half")

    check_interruption(initial_count, 144)

    # Second interruption: stop after all observations and daily summaries
    deliver_last_day(final_rows, previous_days, stop="daily")

    check_interruption(initial_count, 288 + 12)

    # Complete the delivery and verify the publication date
    deliver_last_day(final_rows, previous_days)

    marker = publication()

    assert marker["through"] == "2017-02-28"

    # Compare all stored data with the original CSV files
    check_source()

    # Record the current database update sequence
    database = request("GET", "")
    saved_sequence = database["update_seq"]

    # Verify that repeating the delivery leaves the database unchanged
    deliver_last_day(final_rows, previous_days)

    assert request("GET", "")["update_seq"] == saved_sequence

    # Verify that a conflicting observation is rejected
    check_conflict(final_rows[0])

    assert request("GET", "")["update_seq"] == saved_sequence

    print("Recovery, replay and conflict checks passed.")


if __name__ == "__main__":
    recover()