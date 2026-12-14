# What the prototype returned

The planner's comparison covered 90 days at twelve stations. It returned 1,080 daily rows. In 29 of 30 repeated requests, the full response arrived in about 141 ms or less.

## Query timings

| Request | Rows | First run (ms) | Median (ms) | 95th percentile (ms) | Goal (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dongsi, one hour | 1 | 6.08 | 3.65 | 3.94 | 250 |
| Dongsi, seven days | 168 | 25.00 | 25.06 | 27.53 | 2,000 |
| Twelve sites, 90 days | 1,080 | 135.02 | 134.25 | 140.93 | 2,000 |
| Twelve sites, 48 months | 576 | 72.89 | 73.10 | 74.17 | 2,000 |

Run `docker compose run --rm app python verify.py time` to repeat the measurement. Each timer starts before checking the last published date and stops after Python decodes the response. It excludes container startup, printing and drawing a chart. The first request is shown separately. The median and 95th percentile use 30 more requests in sequence. Sorting those times from fastest to slowest gives the 95th percentile at position 29.

All four requests met the local goals chosen for this exercise. They represent one user checking a point or refreshing a chart. The 48-month request returns fewer rows than the 90-day request because the database already holds a summary for each month.

The test ran on 14 December 2026 on an AMD Ryzen 7 7700X with Docker Desktop on Windows, Python 3.11 and CouchDB 3.5.0. The database had already been queried. These results cannot predict performance on another machine or with many simultaneous users.

## Accuracy and failure tests

- **Clean start.** A fresh Docker environment loaded the twelve station files from the bundled ZIP. After restarting CouchDB, the database still held 438,877 documents. All four queries passed in both preview and full output mode. All 14 unit tests passed in the Python container.

- **Source comparison.** A separate calculation read the CSVs directly. All 420,768 hourly observations, 17,532 station-days and 576 station-months matched, including leap day. Counts and nulls had to match exactly. The tolerance for calculated sums and means was 0.000001. All four example requests returned the expected records in order.
- **Two interruptions.** A separate database held 420,480 hourly records through 27 February 2017. The test stopped the final delivery after 144 writes. On retry it stopped after all 288 hours and 12 daily summaries. Both times the daily and monthly queries refused the incomplete period. After the last retry, the same full CSV check passed. The test uses controlled stops in the loader. It does not simulate loss of a disk.
- **Replay.** A second full import left CouchDB's update sequence unchanged. The database held 438,877 documents before and after, including one publication record. Repeating the final delivery also made no changes.
- **Conflict.** In the test database, an attempt to load a different PM10 value for `h:Aotizhongxin:2017-02-28T00` raised an error with the ID and left the stored value intact.
- **Lost response.** A unit test simulated a partial bulk write followed by a lost reply. The loader rechecked the saved values and only sent the missing document again.

The [README](README.md) lists the commands for reproducing each check.
