# What the prototype returned

The planner's comparison covered 90 days at twelve stations. It returned 1,080 daily rows. In 29 of 30 repeated requests, the full response arrived in about 141 ms or less.

## Query timings

| Request | Rows | First run (ms) | Median (ms) | 95th percentile (ms) | Goal (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dongsi, one hour | 1 | 6.08 | 3.65 | 3.94 | 250 |
| Dongsi, seven days | 168 | 25.00 | 25.06 | 27.53 | 2,000 |
| Twelve sites, 90 days | 1,080 | 135.02 | 134.25 | 140.93 | 2,000 |
| Twelve sites, 48 months | 576 | 72.89 | 73.10 | 74.17 | 2,000 |

Run `docker compose run --rm app python verify.py time` to repeat the experiment. The timer starts before getting the most recent published date and finishes after Python decodes the response. It doesn’t include container startup or printing the results. Additionally, the first request is printed out individually. Calculation of the median and 95th percentile is done using 30 additional consecutive requests, sorted in ascending order. The 95th percentile is located in the 29th position.

Each of the four requests met the targets I set for this prototype. The test represents one user who wants to check a single reading or refresh a chart. There are fewer rows in the 48-month request than in the 90-day request since the database stores one monthly summary per station for each of the 48 months.

The experiment was conducted on 14th December 2026 using AMD Ryzen 7 7700X CPU, Docker Desktop on Windows with Python 3.11 and CouchDB 3.5.0. This report cannot be used to estimate performance on other hardware or with multiple simultaneous requests.

## Accuracy and failure tests

- **Clean start.** The new environment successfully loaded all twelve files of the stations bundle. There were still 438,877 docs in the database after restarting CouchDB. All four requests were successfully performed in both preview and all output modes. All fourteen Python tests were successfully passed inside the Python container.

- **Source comparison.** Another Python test read the original CSV files directly. It checked a total of 420,768 hourly observations, 17,532 daily summaries and 576 monthly summaries. There were no data losses or discrepancies. Leap day was considered as well. Sums and means could not differ more than 0.000001. All four example requests returned all required records in the right sequence.
- **Two interruptions.** The test database contained 420,480 hourly observations through 27 February 2017. The test stopped the transfer after 144 of the last day’s 288 hourly records. On retry, the test stopped after all 288 hourly records and 12 daily summaries had been saved, before the monthly summaries were saved. In both cases the monthly and daily queries rejected the incomplete period. The final retry passed all CSV checks. Both stops were programmed into the test. This test does not model a disk failure.
- **Replay.** The second full transfer did not change the CouchDB update sequence. There were 438,877 documents before and after the import, including one publication record.
- **Conflict.** In test database there was an attempt to write different PM10 value to `h:Aotizhongxin:2017-02-28T00` which resulted in failing with an error message and leaving current value untouched.
- **Lost response.** A unit test simulated a partial bulk write followed by a lost reply on retry. The loader resubmitted only the missing document and checked that both documents had been saved.

The [README](README.md) lists the commands for reproducing each check.
