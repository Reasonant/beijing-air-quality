"""Manage communication with CouchDB and prepare the required databases."""

import base64
import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


# Define the CouchDB server address and database name
SERVER = "http://db:5984"
DATABASE = os.getenv("DATABASE", "beijing")


def request(method, path, body=None):
    """ Function used to communicate with CouchDB."""

    # Construct the URL for server-level or database-level requests
    if path.startswith("/"):
        url = SERVER + path
    else:
        url = SERVER + f"/{DATABASE}/{path}"

    # Prepare and encode the credentials for HTTP Basic Authentication
    credentials = "admin:" + os.environ["COUCHDB_PASSWORD"]

    credentials_bytes = credentials.encode()
    encoded_credentials = base64.b64encode(credentials_bytes)
    token = encoded_credentials.decode()

    # Define the authentication and content type headers
    headers = {
        "Authorization": "Basic " + token,
        "Content-Type": "application/json"
    }

    # Convert the request body into JSON and encode it as bytes
    if body is not None:
        json_body = json.dumps(body, allow_nan=False)
        data = json_body.encode()
    else:
        data = None

    # Send the HTTP request and convert the response into Python data
    req = Request(url, data, headers, method=method)

    with urlopen(req, timeout=60) as response:
        return json.load(response)


def setup():
    """ Function used to create the required databases."""

    # Docker may start the application before CouchDB is ready.
    # Allow up to 60 connection attempts with a one-second delay between attempts.
    for attempt in range(60):

        try:
            request("GET", "/_up")
            break

        except (URLError, OSError):

            if attempt == 59:
                raise

            time.sleep(1)

    # Define the CouchDB system databases and the application database
    databases = ("_users", "_replicator", "_global_changes", DATABASE)

    # Create each database with one shard (q=1) and one copy (n=1)
    # because the project runs on a single CouchDB instance.
    for name in databases:

        try:
            request("PUT", f"/{name}?q=1&n=1")

        except HTTPError as error:

            # Ignore error 412 because the database already exists
            if error.code != 412:
                raise


def publication():
    """ Function used to retrieve the latest date through which data has been verified."""

    # Retrieve the publication document from CouchDB
    try:
        return request("GET", "published")

    except HTTPError as error:

        # Raise unexpected HTTP errors
        if error.code != 404:
            raise

        # Return an empty publication marker if the document does not exist
        marker = {
            "_id": "published",
            "through": ""
        }

        return marker