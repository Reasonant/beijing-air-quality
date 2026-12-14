"""Test data processing, database retries, queries and verification."""

import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import load
import query
import verify
from data import archive, check_day, observation, summarize
from recovery import require_hidden


class DataTests(unittest.TestCase):
    """ Class for checking how the application reads and summarizes observations."""

    def setUp(self):
        """Method used to create a fresh example CSV row before each test."""

        self.row = {
            "year": "2016",
            "month": "2",
            "day": "29",
            "hour": "0",
            "station": "Dongsi",
            "PM2.5": "NA",
            "PM10": "13",
            "wd": "NW",
            "noise": "20"
        }

    def test_bundled_station_files(self):
        """Method to check that the archive contains exactly 12 CSV files."""

        files = []

        # Collect all files inside the ZIP archive
        with archive() as source:

            for entry in source.infolist():

                if not entry.is_dir():
                    files.append(entry.filename)

        # Verify the number and format of the files
        self.assertEqual(len(files), 12)

        for filename in files:
            self.assertTrue(filename.endswith(".csv"))

    def test_calendar_and_fields(self):
        """Method to accept leap day and reject invalid dates, hours and numbers."""

        # Verify that a valid leap day and additional fields are accepted
        doc = observation(self.row)

        self.assertEqual(doc["_id"], "h:Dongsi:2016-02-29T00")
        self.assertEqual(doc["noise"], 20)
        self.assertEqual(doc["wd"], "NW")

        # Change only one field at a time
        invalid_fields = {
            "year": "2015",
            "PM10": "NaN",
            "hour": "24"
        }

        for field, value in invalid_fields.items():

            row = self.row.copy()
            row[field] = value

            with self.assertRaises(ValueError):
                observation(row)

    def test_incomplete_or_duplicate_hours(self):
        """Method to accept a complete day and reject missing or repeated hours."""

        # Generate 24 valid hourly observations
        hours = []

        for hour in range(24):

            row = self.row.copy()
            row["hour"] = str(hour)

            hours.append(observation(row))

        check_day(hours, "Dongsi", "2016-02-29")

        # Remove hour 23, then try replacing it with another hour 00
        missing_hour = hours[:-1]
        duplicate_hour = missing_hour + [hours[0]]

        for invalid_day in (missing_hour, duplicate_hour):

            with self.assertRaises(ValueError):
                check_day(invalid_day, "Dongsi", "2016-02-29")

    def test_independent_nulls(self):
        """Method to keep valid PM10 readings when PM2.5 is missing."""

        doc = observation(self.row)
        daily = summarize([doc], "2016-02-29")

        self.assertIsNone(daily["PM2.5"]["mean"])
        self.assertEqual(daily["PM10"]["mean"], 13)

    def test_weighted_month(self):
        """Method to give each valid hourly measurement equal weight."""

        # Create two days with different numbers of valid measurements
        measurements = {
            "2016-02-01": [10],
            "2016-02-02": [30, 30, 30]
        }

        days = []

        # Generate daily summaries from the example measurements
        for day, values in measurements.items():

            rows = []

            for value in values:

                row = {
                    "station": "Dongsi",
                    "PM10": value,
                    "PM2.5": None
                }

                rows.append(row)

            days.append(summarize(rows, day))

        # Verify the weighted monthly mean and the leap year's expected hours
        month = summarize(days, "2016-02")

        self.assertEqual(month["PM10"]["mean"], 25)
        self.assertEqual(month["expected"], 29 * 24)
        self.assertIsNone(month["PM2.5"]["mean"])


class RetryTests(unittest.TestCase):
    """Class for simulating database failures without contacting CouchDB."""

    @patch("load.time.sleep")
    @patch("load.request")
    def test_partial_write_then_lost_reply(self, mock_request, mock_sleep):
        """Method to retry only the missing document after a partial write."""

        first = {"_id": "a"}
        second = {"_id": "b"}

        # Simulate the sequence of database responses during a partial write
        mock_request.side_effect = [
            {"rows": []},
            [{"id": "a", "ok": True}, {"id": "b", "error": "conflict"}],
            {"rows": [{"doc": first}]},
            {"rows": [{"doc": first}]},
            TimeoutError(),
            {"rows": [{"doc": first}, {"doc": second}]}
        ]

        load.save_batch([first, second])

        # Verify that the fifth request retries only the missing document
        retry = mock_request.call_args_list[4]

        self.assertEqual(retry.args[2], {"docs": [second]})

    @patch("load.request")
    def test_conflict_is_never_overwritten(self, mock_request):
        """Method to stop after reading a document with conflicting content."""

        # Simulate an existing document and a conflicting measurement
        saved = {"_id": "a", "PM10": 3}
        changed = {"_id": "a", "PM10": 4}

        mock_request.return_value = {
            "rows": [{"doc": saved}]
        }

        # Verify that the conflict raises an error without another request
        with self.assertRaisesRegex(ValueError, "a"):
            load.save_batch([changed])

        self.assertEqual(mock_request.call_count, 1)

    @patch("load.time.sleep")
    @patch("load.request")
    def test_retry_limit(self, mock_request, mock_sleep):
        """Method to stop after the initial attempt and three retries."""

        # Simulate a database that continuously fails to respond
        mock_request.side_effect = TimeoutError()

        with self.assertRaises(RuntimeError):
            load.save_batch([{"_id": "a"}])

        self.assertEqual(mock_request.call_count, 4)


class QueryTests(unittest.TestCase):
    """Class for checking publication dates and query boundaries."""

    @patch("query.publication")
    def test_partial_delivery_is_hidden(self, mock_publication):
        """Method to reject queries that require the unfinished final day."""

        # Simulate a database published through 27 February 2017
        mock_publication.return_value = {
            "through": "2017-02-27"
        }

        # Both queries require data through 28 February 2017
        for name in ("daily", "monthly"):

            with self.assertRaises(ValueError):
                query.query(name)

    @patch("query.publication")
    @patch("query.request")
    def test_week_boundaries(self, mock_request, mock_publication):
        """Method to check that the week covers 16 through 22 December 2016."""

        # Simulate a completely published database
        mock_publication.return_value = {
            "through": "2017-02-28"
        }

        mock_request.return_value = {"rows": []}

        query.query("week")

        # Extract the URL parameters sent to the simulated database
        path = mock_request.call_args.args[1]
        parameters = parse_qs(urlsplit(path).query)

        # Verify the starting and ending boundaries
        self.assertEqual(parameters["startkey"], ['"h:Dongsi:2016-12-16T00"'])
        self.assertEqual(parameters["endkey"], ['"h:Dongsi:2016-12-23T00"'])
        self.assertEqual(parameters["inclusive_end"], ["false"])


class VerificationTests(unittest.TestCase):
    """Class for checking that verification detects incorrect results."""

    @patch("recovery.query")
    def test_premature_results_fail_recovery_check(self, mock_query):
        """Method to fail if a query returns normally during an incomplete delivery."""

        mock_query.return_value = []

        with self.assertRaises(AssertionError):
            require_hidden()

    def test_summary_checker_catches_wrong_mean(self):
        """Method to reject a mean of 20 when the correct mean is 25."""

        values = [10, 30, 30, 30]

        incorrect = {
            "sum": 100,
            "count": 4,
            "mean": 20
        }

        with self.assertRaises(AssertionError):
            verify.check_stat(incorrect, values)

    def test_empty_means_must_be_null(self):
        """Method to reject a mean of zero when no measurements exist."""

        incorrect = {
            "sum": 0,
            "count": 0,
            "mean": 0
        }

        with self.assertRaises(AssertionError):
            verify.check_stat(incorrect, [])

    def test_95th_percentile(self):
        """Method to check the 95th percentile using 30 values in reverse order."""

        times = list(range(30, 0, -1))

        self.assertEqual(verify.percentile95(times), 29)


if __name__ == "__main__":
    unittest.main()