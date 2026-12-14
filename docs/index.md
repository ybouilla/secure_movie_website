# Movie Explorer

A movie explorer built on a simple CSV dataset, used as a showcase of production-grade web engineering.

The dataset is small and static on purpose: the goal is to show how the same app would be built to scale and stay secure in production.
It includes load-balanced replicas, multi-level caching, an optional PostgreSQL warehouse with automatic fallback,
container hardening (non-root, read-only, rootless Podman, optional gVisor) and a CI covering
tests, load, performance and energy use.

| Page | What is in it |
|---|---|
| [Getting started](getting-started.md) | requirements, running without Docker, development mode |
| [Using the website](usage.md) | the movie search and the statistics page |
| [Architecture](architecture.md) | the stack, what happens on a request, the API routes |
| [Deployment](deployment.md) | Docker, scaling, Podman, Cloudflare |
| [Caching](caching.md) | the cache layers and memcached |
| [Security](security.md) | container hardening, limits on requests, gVisor |
| [Data warehouse](data-warehouse.md) | PostgreSQL, the star schema and the dbt pipeline |
| [Tests](testing.md) | how to run them |
| [CI/CD](ci-cd.md) | every job and when it fails |
| [Performance and energy](performance.md) | bundle size, budgets, latency and energy estimates |
