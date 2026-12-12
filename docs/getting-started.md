# Getting started

Not needed if you only use Docker: see [Deployment](deployment.md).

## Requirements and build

The project requires the following dependencies:

* [`uv`](https://docs.astral.sh/uv/) or any other Python virtual environment
* npm (version 10 or above) or pnpm
* [nodejs](https://nodejs.org/en/download/), version 22 or above.


* The following assumes you are using [`uv`](https://docs.astral.sh/uv/) package manager.

(*Note: this project uses `uv` as the package manager. Other package managers may work but have not been tested.*)
```shell
uv venv --python 3.12  # version 3.12
source .venv/bin/activate
uv pip install -r requirements.txt
```

* Using the `npm` package manager (other package managers should work but have not been tested)
```shell
cd frontend
npm install
npm run build
```

## Run without Docker

Not recommended for production. 
Run the following command from the project root directory:

```shell
source .venv/bin/activate
gunicorn --bind 0.0.0.0:5000 backend.wsgi:app
```
Then open the application in your web browser: http://localhost:5000
If it does not work, try to open it from an incognito browser window

## Development mode

for debugging or switching to development mode

* **for backend**:
```shell
cd backend
flask --app app.py --debug run
```
  (with memcached: `../scripts/localcache.sh run flask --app app.py --debug run`, then `../scripts/localcache.sh flush` after changing how an answer is computed)
* **for frontend**:

```shell
cd frontend
npm start
```


To run the full project in development mode, start the backend and frontend in two separate terminals.

## Code quality hooks

Python (`backend/`) is linted and formatted by `ruff`, also checked in CI (`.github/workflows/ruff.yml`). To run it before each commit:

```shell
uv run --project backend pre-commit install
```

The front end uses [Biome](https://biomejs.dev):

```shell
cd frontend
npm run lint      # report
npm run format    # fix
```
