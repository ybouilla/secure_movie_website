# Architecture

The site is a React single-page app served by a small Flask API. The API reads `backend/movies.csv` once (`backend/load_csv.py` repairs the records that span several lines) and keeps it as a pandas DataFrame in memory, so by default there is no database in the request path. With `DATA_SOURCE=postgres` (or `auto`) the API reads the PostgreSQL warehouse instead, see [Data warehouse](data-warehouse.md#using-the-database-from-the-website). The project also has an ELT pipeline that loads the CSV into a database, which the API can read. This makes the solution more scalable (see [Data warehouse](data-warehouse.md)).

## The stack

```mermaid
flowchart LR
    user(["Browser<br/>React app + its own cache"])
    cf["Cloudflare<br/>HTTPS, WAF, edge cache"]

    subgraph stack["docker compose / podman-compose"]
        nginx["nginx :8080<br/>load balancer<br/>response cache 60 s"]
        subgraph replicas["app replicas, 2 by default (--scale app=N)"]
            app1["gunicorn + Flask<br/>replica 1<br/>movies.csv in memory"]
            app2["gunicorn + Flask<br/>replica N<br/>movies.csv in memory"]
        end
        mc[("memcached<br/>64 MB, shared answers")]
    end

    user -->|"http://localhost:5000"| nginx
    user -.->|"HTTPS (optional)"| cf
    cf -.->|"tunnel"| nginx
    nginx -->|"each request goes to one replica"| app1
    nginx --> app2
    app1 <-->|"answers"| mc
    app2 <-->|"answers"| mc

    subgraph optional["optional data warehouse (PostgreSQL)"]
        csv[("movies.csv")] -->|"python loader"| raw[("PostgreSQL<br/>raw.movies")]
        raw -->|"dbt"| star[("star schema")]
    end
    app1 -.->|"DATA_SOURCE=postgres"| star
    app2 -.-> star
```

nginx is the only entry point. It finds the replicas through the network's DNS name `app` (so scaling up or down needs no reload) and answers repeated `/allmovies` and `/statistics` requests from its own cache. The replicas share the answers they compute through memcached. Cloudflare and the PostgreSQL pipeline are optional.

## What happens when you browse

```mermaid
sequenceDiagram
    actor U as User
    participant R as React app
    participant N as nginx
    participant F as Flask replica
    participant M as memcached
    participant D as DataFrame in memory

    U->>R: opens the site
    R->>N: GET / (index.html and the JavaScript)
    N->>F: forward
    F-->>R: static files from frontend/build

    alt this page was fetched less than 5 minutes ago
        R->>R: answered by the React Query cache, no request at all
    else not in the browser's cache
        R->>N: GET /allmovies?start=0&end=20&genre=...&order_by=...
        alt same URL answered during the last 60 s
            N-->>R: 201 JSON, X-Cache-Status HIT
        else not in the cache
            N->>F: forward to one replica
            alt in the worker's memory, or already in memcached
                F->>M: get (unless it is in the worker's memory)
                M-->>F: the stored JSON
            else computed now
                F->>D: filter, sort, take 20 rows
                D-->>F: movies, total, genres
                F->>M: set, for the other replicas
            end
            F-->>N: 201 JSON, X-App-Cache memory, memcached or miss
            N-->>R: 201 JSON, X-Cache-Status MISS
        end
        R->>R: keeps the answer in the React Query cache
    end

    U->>R: scrolls down, or changes a filter or the sort
    R->>R: scroll: ask for the next page. Filter: abort the pending request, empty the list
    R->>N: GET /allmovies?start=20&end=40&...
```

## Inside the page

```mermaid
flowchart TD
    filters["Filters: search, genres, language,<br/>minimum rating, years, sort"] --> debounce["the search text is debounced 300 ms"]
    debounce --> reload["reload: abort the pending request,<br/>empty the list"]
    reload --> page1["GET /allmovies, page 1 (20 movies)"]
    page1 --> cards["cards in grid or list view,<br/>skeletons while loading"]
    page1 -->|"no result"| empty["empty state with Clear all filters"]
    cards -->|"bottom sentinel enters the viewport"| next["GET /allmovies, next page"]
    next --> cards
    next -->|"no more results"| finish["End of results"]
    cards -->|"top sentinel enters the viewport"| prev["load the previous page"]
    prev --> cards
```

| Route | Purpose | Parameters |
|---|---|---|
| `GET /` | the React app (`frontend/build`) | |
| `GET /allmovies` | a page of movies, plus total, genre list and maxima | `start`, `end`, `title`, `genre` (repeatable), `lang`, `score`, `dates` (twice), `order_by`, `order_desc` |
| `GET /statistics` | quartiles and counts by language and genre for the charts page | `dates` (twice) |

Both API routes answer `201` with JSON. The `/statistics` page of the app draws its charts from that answer.
