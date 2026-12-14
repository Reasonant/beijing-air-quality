# Beijing air quality in CouchDB

On 19 December 2016, Dongsi station recorded a PM2.5 value of 494 at hour 23. Was that one unusual hour, part of a longer episode or a pattern across Beijing? This small batch project lets an analyst look up the hour, a planner compare stations and a manager examine four years of monthly summaries.

Imagine it is the morning of 1 March 2017. The city has just received the readings for 28 February. The loader uses the original dates from the [UCI dataset](https://doi.org/10.24432/C5RK5G) to simulate that delivery. The time zone is unspecified. The twelve locations are monitoring sites. Each reading describes a site, so the results cannot establish exposure across an entire district.

## Run it

Install Docker with Compose and start Docker Desktop if you use it. Open a terminal in this folder. Create a plain text file named `.env` with one line, replacing the example with your own local password. Use letters and numbers so the shell will not interpret special characters.

```text
COUCHDB_PASSWORD=replaceWithYourOwnPassword
```

Keep this file private. Git and the image build exclude it. Start the project and watch the progress.

```sh
docker compose up --build -d
docker compose logs -f app
```

The Python container sets up the database, loads the data and exits after printing `Verified through 2017-02-28`. The database stays running. If needed, use Ctrl+C to leave the log display. The first run takes several minutes. Only Docker needs to be installed on the host.

## Ask four questions

Run each command from the same directory. The examples display the first three records at most. Add `--all` after the request name to see every row. Each row includes both pollutants.

| Who uses the data and when? | Command | Result |
| --- | --- | --- |
| An analyst checks a peak flagged on a chart. | `docker compose run --rm app python query.py point` | One Dongsi reading at hour 23 on 19 December 2016, with PM2.5 of 494 and PM10 of 566. |
| The analyst checks how long the episode lasted and examines temperature and wind. | `docker compose run --rm app python query.py week` | 168 hours at Dongsi from 16 to 22 December 2016. |
| At a weekly review, a planner checks whether the same dates show peaks at several locations. | `docker compose run --rm app python query.py daily` | 90 days × 12 sites = 1,080 rows from 1 December 2016 to 28 February 2017. |
| At month-end, a manager compares the same month across years to identify seasonal patterns. | `docker compose run --rm app python query.py monthly` | 48 months × 12 sites = 576 rows from March 2013 through February 2017. |

A future dashboard could draw charts from these results. The example commands demonstrate the reads a dashboard would need. A daily batch is suitable for reviewing past conditions. Live public warnings would require a faster data feed.

## How the project works

1. **Read** — [data.py](data.py) reads 24 hours for each station per day. It checks station names and dates and rejects missing or repeated hours. It preserves missing measurements as JSON `null`.
2. **Store** — [setup.py](setup.py) connects to CouchDB. [load.py](load.py) writes groups of up to 1,000 documents, checks each response and reads back the values. The first load processes the historical data month by month. It delivers the last day separately to simulate a new batch.
3. **Summarize** — For each station, the loader saves daily and monthly sums, valid counts and means for PM2.5 and PM10. Each summary includes the expected number of hours. The loader closes a month only when the last day arrives.
4. **Read back** — [query.py](query.py) checks the last verified date before looking up an ID or a range of IDs.

### Why do the IDs have different orders?

CouchDB already keeps document IDs in order. With `h:Dongsi:2016-12-19T23`, one station's hours sit together. With `d:2016-12-19:Dongsi`, all stations on that date sit together. The same applies to `m:2016-12:Dongsi` for a month. A 90-day comparison reads 1,080 summaries instead of fetching 25,920 hourly records and repeating the calculation.

### Why count valid readings?

Dingling has 24 rows on 12 October 2016. None contains a PM2.5 reading, so the daily PM2.5 mean is null. Thirteen contain PM10 readings, giving a mean of 83.77. A zero would falsely suggest clean air.

For October, Dingling has 619 valid PM2.5 readings out of 744 expected. Dividing their total by 619 gives **76.43**. Giving each day equal weight would give **81.21** because some days have fewer valid readings. Monthly summaries therefore add daily sums and divide by the combined valid count. Only the displayed examples are rounded.

## What happens if a load stops?

Run `docker compose run --rm app python load.py` again after the previous writer has stopped. Keep one loader running at a time. The same station and hour always produce the same ID. The loader skips identical records, fills gaps and stops if an existing value differs. A changed source needs investigation. The loader never silently replaces it.

CouchDB can save part of a batch. If a bulk write times out, the loader checks stored values before trying again, up to three retries. It updates a separate `published` record only after checking all required observations and summaries. If that final update loses its connection, rerun the loader. It checks which date was saved before deciding whether to update the record again. The supplied queries refuse a request covering an unfinished date. Someone reading the database directly could bypass that check.

## Verify the results

| Command | What it checks |
| --- | --- |
| `docker compose run --rm app python -m unittest -v` | Small tests including leap day, nulls, invalid hours, partial writes and a simulated lost reply. |
| `docker compose run --rm app python verify.py data` | Compare the stored observations, summaries and four requests with independent calculations from the CSVs. |
| `docker compose run --rm app python verify.py time` | Time each request once, then 30 more times. See [measurements](RESULTS.md). |
| `docker compose run --rm app python recovery.py` | Create a separate test database. Stop halfway through the last delivery, resume and stop after daily summaries, then finish and check every value. Each run stores another test copy. |

Use `docker compose down` to stop the project. Named volumes preserve the database. Starting again checks the existing records. No CouchDB ports are published to the host.

## Limits and a possible next step

This prototype uses one local CouchDB node. Its volume survives a container restart, but losing the disk would require a backup or a reload. Future sensors can add numeric measurements without changing existing documents. New kinds of text measurements or summary rules would need explicit parsing and tests.

For a larger deployment, create a CouchDB cluster on separate machines, choose the number of shards and replicas, and replicate the database into it. Pause writes for the final synchronization. Repeat the value checks and query timings before redirecting readers. Test node failure and restore from backup separately. Local timings say little about concurrent users or network delays.

## Sources

`stations.zip` is the unmodified inner archive `PRSA2017_Data_20130301-20170228.zip` from UCI, renamed for convenience. It contains only the twelve station CSVs. The loader checks its SHA-256 checksum. After the Docker images are available, no connection to UCI is needed.

- Chen, S. (2017). [Beijing Multi-Site Air Quality](https://doi.org/10.24432/C5RK5G) [Data set]. UCI Machine Learning Repository. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The project converts station rows into JSON and calculates its own summaries.
- Apache Software Foundation. [CouchDB document reads and bulk writes](https://docs.couchdb.org/en/stable/api/database/bulk-api.html), [Docker installation](https://docs.couchdb.org/en/stable/install/docker.html) and [cluster setup](https://docs.couchdb.org/en/stable/setup/cluster.html).
