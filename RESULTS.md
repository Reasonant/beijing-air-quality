# What the prototype returned

The planner's comparison covered 90 days at twelve stations. It returned 1,080 daily rows. In 29 of 30 repeated requests, the full response arrived in about 141 ms or less.

## Query timings

| Request | Rows | First run (ms) | Median (ms) | 95th percentile (ms) | Goal (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dongsi, one hour | 1 | 6.08 | 3.65 | 3.94 | 250 |
| Dongsi, seven days | 168 | 25.00 | 25.06 | 27.53 | 2,000 |
| Twelve sites, 90 days | 1,080 | 135.02 | 134.25 | 140.93 | 2,000 |
| Twelve sites, 48 months | 576 | 72.89 | 73.10 | 74.17 | 2,000 |

Run `docker compose run --rm app python verify.py time` to repeat the experiment. The timer starts before getting the most recent publish date and finishes after getting the decoded response by Python. It doesn’t include containers startup and generating plots. Additionally, the first request is printed out individually. Calculation of the median and 95 percentile is done using 30 additional consecutive requests, sorted in ascending order. The 95 percentile is located on the 29th position.

Each of four requests met the conditions set up locally as criteria of this assignment. It represents actions of one user who wants to make a point or refresh a chart. There are fewer rows in response from 48-month request compared to the 90-day request since the summary table is pre-loaded for each month in the database.

Experiment was conducted on 14th December 2026 using AMD Ryzen 7 7700X CPU, Docker Desktop on Windows with Python 3.11 and CouchDB 3.5.0. This report cannot be used to estimate performance on another hardware or multiple simultaneous requests.
## Accuracy and failure tests

- **Clean start.** The new environment successfully loaded all twelve files of the stations bundle. There were still 438,877 docs in the database after restarting CouchDB. All four requests were successfully performed in both preview and all output modes. All fourteen Python tests were successfully passed inside the Python container.

- **Source comparison.** Another test parsed CSV files manually. There were 420,768 observations per hour, 17,532 station days and 576 station months included. There were no data losses or discrepancies. Leap day was considered as well. Sums and means could not differ more than 0.000001. All four example requests returned all required records in right sequence.
- **Two interruptions.** The other database contained 420,480 observations per hour until 27 of February of 2017. Test stopped the transfer on the last 144th writing. On retry test stopped after 288 hours and 12 daily records. In both cases monthly and daily queries declined the request because of incomplete period. The final retry passed all full CSV checks. Test uses programmatically setted stops in the loader. This test does not model failure of disk drive.
- **Replay.** Second full transfer did not change the couchdb update sequence. There were 438,877 docs before and after the import and one publication record.
- **Conflict.** In test database there was an attempt to write different PM10 value to `h:Aotizhongxin:2017-02-28T00` which resulted in failing with an error message and leaving current value untouched.
- **Lost response.** Unit test simulated situation when part of bulk writing request was successful and reply is dropped. Loader correctly read values, checked for differences and resubmitted only the missing document.

The [README](README.md) lists the commands for reproducing each check.











