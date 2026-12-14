# Security

## Security hardening

The containers are locked down (`docker-compose.yml`, `Dockerfile`):

| Measure | Where |
|---|---|
| Runs as a non-root user: uid 10001 for the app and the pipeline, uid 101 for nginx (the `nginx-unprivileged` image, listening on port 8080), uid 70 for PostgreSQL, the image's `memcache` user for memcached | every service |
| All Linux capabilities dropped (`cap_drop: ALL`) and `no-new-privileges` | every service |
| Read-only root filesystem; only small `tmpfs` mounts are writable: `/tmp`, nginx's generated config and its response cache (`/var/cache/nginx`, in memory), PostgreSQL's socket directory (and its data volume) | `app`, `nginx`, `memcached`, `db` |
| Cap on the number of processes; memory limit | `app`, `nginx`, `memcached`, `db` (processes); `app`, `memcached` (memory) |
| Fully qualified image names (`docker.io/...`), so the registry is never guessed | all images |
| The database port is published on `127.0.0.1` only; memcached (no authentication) publishes no port at all, only the other containers can reach it | `db`, `memcached` |

## Limits on requests

| Protection | Default | Setting |
|---|---|---|
| Query parameters are checked (`backend/params.py`); a bad value gets `400` and a message | always on | |
| One request returns at most 500 movies, also when `end` is not given | always on | `MAX_PAGE_SIZE` in `backend/params.py` |
| API requests (`/allmovies`, `/statistics`) per client address, cached answers included; beyond it nginx answers `429`. Static files are not limited | 10 per second, 40 at once | `API_RATE_LIMIT`, `API_RATE_BURST` |
| `X-No-Cache: 1` skipping the nginx cache | refused | `ALLOW_CACHE_BYPASS=1`, for load tests |

The request limit and the cache rule are nginx's: gunicorn or Flask run on their own do not have them. The limit slows down one noisy client; it does not stop an attack from many addresses (that is the job of a service such as Cloudflare). Adding an unused parameter to the URL still avoids the nginx cache; such requests count against the limit, and the app's own cache ignores the parameter.

Behind the Cloudflare tunnel every request reaches nginx from the tunnel container, so all visitors would share one limit. Tell nginx to trust the visitor address Cloudflare sends, from the compose network only, and publish the port on this machine only (otherwise someone reaching it directly could, on some setups, forge that header):

```bash
docker network inspect "$(basename "$PWD" | tr 'A-Z' 'a-z')_default" -f '{{(index .IPAM.Config 0).Subnet}}'
```

```bash
TRUSTED_PROXY=<that subnet> PORT=127.0.0.1:5000 CLOUDFLARE_TUNNEL_TOKEN=<token> docker compose --profile cloudflare up -d
```

## Extra isolation with gVisor (optional)

[gVisor](https://gvisor.dev) is a container runtime (`runsc`) that puts a small user-space kernel between a container and the host's Linux kernel. If nginx, Flask or one of their libraries were exploited, the attacker would meet gVisor and not the host kernel. It comes on top of the other measures (non-root user, read-only filesystem, no capabilities, rootless Podman). Since the app is a read-only movie API without uploads or user code, this is defence in depth, not a necessity: it is **off by default**.

```shell
# once: install gVisor (Debian / Ubuntu; other systems: https://gvisor.dev/docs/user_guide/install/)
curl -fsSL https://gvisor.dev/archive.key | sudo gpg --dearmor -o /usr/share/keyrings/gvisor-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/gvisor-archive-keyring.gpg] https://storage.googleapis.com/gvisor/releases release main" | sudo tee /etc/apt/sources.list.d/gvisor.list
sudo apt-get update && sudo apt-get install -y runsc
sudo runsc install                                       # registers the runtime "runsc" in Docker
sudo runsc install --runtime runsc-hostnet -- --network=host   # and "runsc-hostnet", the one the override uses
sudo systemctl restart docker

# then add the override file to any compose command
docker compose -f docker-compose.yml -f docker-compose.gvisor.yml up -d --build
```

- **What is sandboxed:** `app`, `nginx` and `memcached` (`docker-compose.gvisor.yml` only adds `runtime: runsc-hostnet` to them). The database and the one-shot pipeline are left out: nothing exposed there to protect, and heavy disk and shared-memory use that gVisor handles less well.
- **Why "hostnet" and what it costs:** with plain `runsc`, gVisor brings its own network stack, which cannot reach Docker's built-in DNS: the containers cannot find each other by name and nginx answers 502 (this was measured in CI: `connection refused` from `127.0.0.11:53`, while the app was reachable by IP). The `runsc-hostnet` runtime (`--network=host`) keeps gVisor's system-call, file-system and process isolation but uses the host's network stack, so names resolve. The price is that the network stack itself is not sandboxed. Both runtimes are registered by the commands above; use plain `runsc` only if you do not need service names.
- **How to check:** `docker exec <app container> uname -r` shows gVisor's own kernel version, not the host's; `docker inspect -f '{{.HostConfig.Runtime}}' <container>` says `runsc-hostnet`.
- **Cost:** system calls and networking are slower, so expect lower throughput and higher latency. The CI job `gvisor-test` load-tests the plain and the sandboxed stack in the same way and prints both in its job summary, so you can see the figure for yourself.
- **Podman:** `podman-compose -f docker-compose.yml -f docker-compose.gvisor.yml up -d` passes the runtime on (`--runtime runsc-hostnet`), after that name is declared in `containers.conf` (`[engine.runtimes]`: a script that runs `runsc --network=host`, see the gVisor documentation). Rootless Podman with gVisor has extra requirements (cgroups, networking) that I did not test.
- **Docker Desktop and WSL:** gVisor needs a Linux host where you can install a runtime; it is not available by default there.
- On Google Cloud, gVisor is built in (GKE Sandbox, Cloud Run), which would make it free to use if you deploy there.
