# Beijing air quality in CouchDB

The reading on 19 December 2016 at Dongsi station was 494 for PM2.5 at hour 23. Is this just a rare hour, part of an episode or a recurring phenomenon in Beijing? Small batch analytics allows an analyst to check the hour, planner to compare stations, and a manager to study four years of monthly reports.

Let us assume that it is 1 March 2017. The city has received the readings on 28 February 2017. The data is loaded using the original dates from the UCI  database. Time zone is not defined. The twelve data points are monitoring stations. Each reading refers to a specific station and therefore the output does not prove any exposure in a district.

## Run it

Docker with Compose should be installed on your system. In case you use Docker Desktop, start it. Open a terminal in this directory. Create a simple text file called .env containing one line, where the example is replaced with your local password.

```text
COUCHDB_PASSWORD=replaceWithYourOwnPassword
```

This file should be kept confidential. Git ignores this file as well as the image build process does. Run the project and observe its execution.

```sh
docker compose up --build -d
docker compose logs -f app
```

This will create the database, import the data and exit with Verified through 2017-02-28 printed in the container. The database will be running. If needed, press Ctrl+C to exit the log output. This process can take a few minutes on the first attempt. Docker is the only software that needs to be installed on the host system.

## Ask four questions

Execute all commands from the same directory. The samples show only the first three records. Append `--all` after the name of the request to display all rows. Every row contains information about both pollutants.

| Who uses the data and when? | Command | Result |
| --- | --- | --- |
| An analyst checks a peak flagged on a chart. | `docker compose run --rm app python query.py point` | One Dongsi reading at hour 23 on 19 December 2016, with PM2.5 of 494 and PM10 of 566. |
| The analyst checks how long the episode lasted and examines temperature and wind. | `docker compose run --rm app python query.py week` | 168 hours at Dongsi from 16 to 22 December 2016. |
| At a weekly review, a planner checks whether the same dates show peaks at several locations. | `docker compose run --rm app python query.py daily` | 90 days × 12 sites = 1,080 rows from 1 December 2016 to 28 February 2017. |
| At month-end, a manager compares the same month across years to identify seasonal patterns. | `docker compose run --rm app python query.py monthly` | 48 months × 12 sites = 576 rows from March 2013 through February 2017. |

Future dashboards might plot the graphs from these results. The above examples show what a dashboard will have to read. A daily batch will be appropriate for analyzing past situations. Real-time public alerts will require more frequent data flow.

## How the project works

1. **Read** — [data.py](data.py) reads 24 hours of data for each station for each day. It verifies stations names and dates and discards those with missing or duplicate hours. It retains missing values as JSON `null`.
2. **Store** — [setup.py](setup.py) connects to CouchDB. [load.py](load.py) uploads sets of up to 1,000 documents, validates responses and then reads back the data. The first load loads the historic data on a monthly basis. The last day of each month is uploaded separately to create the effect of the new batch.
3. **Summarize** — for each station, the loader uploads daily and monthly summaries of number of valid values, sums and means for PM2.5 and PM10. Each summary also contains the number of expected hours. The loader closes the month only when the last day is loaded.
4. **Read back** — [query.py](query.py) gets the last validated date before getting an ID or set of IDs.

### Why do the IDs have different orders?

Document IDs are already sorted in CouchDB. Having ID format `h:Dongsi:2016-12-19T23` puts together hourly readings of one station; using ID format `d:2016-12-19:Dongsi` brings all readings of all stations on one date. It goes similarly for `m:2016-12:Dongsi` by one month. Calculation of summaries between 3 months now means calculating 1080 instead of pulling 25920 records.

### Why calculate valid readings?

In Dingling on 12 October 2016 there are 24 hourly readings. There is not a single reading with PM2.5 value; this way daily PM2.5 average is null. There are thirteen readings with PM10 value with an average of **83.77**. Otherwise, having average of zero will say that air is totally fine.

In month of October, Dingling had 619 PM2.5 values out of 744. Sum of all these values divided by 619 is **76.43**. Every day counting the same does not make sense, since some days had less readings. This is why monthly summaries use daily sum values divided by sum of all valid readings.

## What happens if a load stops?

Repeat the `docker compose run --rm app python load.py` command after the previous user has stopped. Make sure only one loader is active at once. A particular station and a particular hour always generate the same ID. The loader ignores duplicates, fills in any missing information and stops when there is already a value that has been altered. This indicates that the source has to be investigated. The loader never changes this value without raising any errors.

The CouchDB can retain a partial batch. In case of timeout during bulk write, the loader verifies whether the values have been stored and tries again for a maximum of three attempts. Only then it creates a different `published` record after it has verified all necessary observations and summaries. If there is a disconnection during this final update, repeat the loader operation. It determines which date has been stored and only updates the record if this is the case. The provided queries will not accept any requests for an unfinished date.

## Verify the results

| Command | What it checks |
| --- | --- |
| `docker compose run --rm app python -m unittest -v` | Small tests including leap day, nulls, invalid hours, partial writes and a simulated lost reply. |
| `docker compose run --rm app python verify.py data` | Compare the stored observations, summaries and four requests with independent calculations from the CSVs. |
| `docker compose run --rm app python verify.py time` | Time each request once, then 30 more times. See [measurements](RESULTS.md). |
| `docker compose run --rm app python recovery.py` | Create a separate test database. Stop halfway through the last delivery, resume and stop after daily summaries, then finish and check every value. Each run stores another test copy. |

Use `docker compose down` to stop the project. Named volumes preserve the database. Starting again checks the existing records. No CouchDB ports are published to the host.

## Limits and a possible next step

The prototype employs only one CouchDB instance running locally. The persistence of its data through a container restart remains assured, but in case of loss of the disk, either a backup or a reinitialization will be required. Future sensor types may introduce numeric values while leaving the current format intact. Any new text values or measurement summarizing rules will have to be defined explicitly.

To set up a more extensive system, set up a CouchDB cluster consisting of multiple servers, select the shard and replica count, and replicate the database there. Stop writing operations for the final synchronization. Do all of the testing related to checking of values and measuring of queries before routing the readers to the new location. Test node failure and recovery from backup separately.

## Sources

`stations.zip` is the unmodified inner archive `PRSA2017_Data_20130301-20170228.zip` from UCI, renamed for convenience. It contains only the twelve station CSVs. The loader checks its SHA-256 checksum. After the Docker images are available, no connection to UCI is needed.

- Chen, S. (2017). [Beijing Multi-Site Air Quality](https://doi.org/10.24432/C5RK5G) [Data set]. UCI Machine Learning Repository. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The project converts station rows into JSON and calculates its own summaries.
- Apache Software Foundation. [CouchDB document reads and bulk writes](https://docs.couchdb.org/en/stable/api/database/bulk-api.html), [Docker installation](https://docs.couchdb.org/en/stable/install/docker.html) and [cluster setup](https://docs.couchdb.org/en/stable/setup/cluster.html).
