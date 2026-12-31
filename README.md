# helerm - Helsinki Electronic Records Management Classification System

## Installation

### Manual setup

- Make sure you have the following prerequisites installed:
  - Python 3.12
  - PostgreSQL 17.x
  - [uv](https://docs.astral.sh/uv/) for dependency management

- Install the dependencies and create the virtualenv. `uv` automatically
  creates a `.venv` based on `pyproject.toml` and `uv.lock`.

```bash
uv sync
```

- Activate the virtualenv (optional, you can also prefix commands with `uv run`)

```bash
source .venv/bin/activate
```

- Copy `config_dev.env.example` to `config_dev.env` and edit according
  to your needs. DATABASE_URL is the one setting that you will need to
  uncomment and possibly edit.

- Create a database

```
sudo -u postgres createuser -L -R -S helerm
sudo -u postgres createdb -O helerm helerm
```

- Create database tables etc.

```
python manage.py migrate
```

- To enable Finnish translations, run

```
python manage.py compilemessages
```

- You will probably need a superuser as well

```
python manage.py createsuperuser
```

### Docker compose setup

Make sure you have Docker and Docker Compose 2.x installed. See
https://docs.docker.com/compose/install/ for instructions.

Copy `.docker/django/.env.example` to `.docker/django/.env` and edit according
to your needs. The file is copiously commented.
- See the docker-entrypoint.sh part in .env.example file for setting what
  happens when the container starts.

```
cp .docker/django/.env.example .docker/django/.env
```

Build and start the containers. By default, the container initializes the
database and starts the Django dev server.

```
docker compose up
```

You're now ready to go! The Django dev server is available at http://127.0.0.1:8080/

You can run `manage.py` commands in the container. E.g. to perform database migrations:

```
docker compose exec django python manage.py migrate
```

If you set `DEV_SERVER=False` in `.docker/django/.env` to run uWSGI locally,
collect static files before starting the Django service:

```bash
docker compose run --rm django python manage.py collectstatic --noinput
```

Repeat this command when static assets change. The default development server
does not need this step, and the production image collects static files during
the image build.

## Development

- [uv](https://docs.astral.sh/uv/) is used for dependency management.
  Production dependencies are defined in `[project].dependencies`, development
  dependencies in `[dependency-groups].dev` and the uWSGI production server
  dependencies in `[dependency-groups].prod` in `pyproject.toml`. The
  `uv.lock` file pins the exact resolved versions.

- To install / sync all development dependencies, run

```
uv sync
```

- To add a new dependency, run (this updates `pyproject.toml` and `uv.lock`)

```
uv add <package>
uv add --dev <package>   # development dependency
```

- To upgrade the locked dependencies, run

```
uv lock --upgrade
```

- To start the development server, run

```
python manage.py runserver 127.0.0.1:8080
```

Admin UI is located at http://127.0.0.1:8080/admin/

API root is located at http://127.0.0.1:8080/v1/

## Import

- First you need to import classifications and create attributes

```
python manage.py import_classifications data/helsinki-functions.csv
python manage.py create_attributes
```

- It is also possible to import attributes from an excel file

```
python manage.py import_attributes <excel file>
```

- Temporary step: the old data model requires a function object for every available
  function code even when there is no actual data for the function. Those initial
  functions can be created based on current classification by running

```
python manage.py create_initial_functions
```

- Actual data can then be imported by running

```
python manage.py import_data <data excel file>
```

- To import a function template run

```
python manage.py import_template <data excel file> <sheet name> [template name]
```

## Export

- All data can be exported to a XML file by running

```
python manage.py export_data <xml file>
```

- Or using the API http://127.0.0.1:8080/export/

## ServiceNow sync

Configure `SERVICENOW_URL`, `SERVICENOW_USERNAME` and `SERVICENOW_PASSWORD`
for the ServiceNow instance used by the current environment. Then run:

```
python manage.py sync_servicenow_systems
```

## Commit message format

New commit messages must adhere to the [Conventional Commits](https://www.conventionalcommits.org/)
specification, and line length is limited to 72 characters.

When [`pre-commit`](https://pre-commit.com/) is in use, [`commitlint`](https://github.com/conventional-changelog/commitlint)
checks new commit messages for the correct format.

## Using local Tunnistamo instance for development with docker

### Set tunnistamo hostname

Add the following line to your hosts file (`/etc/hosts` on mac and linux):

    127.0.0.1 tunnistamo-backend

### Create a new OAuth app on GitHub

Go to https://github.com/settings/developers/ and add a new app with the following settings:

- Application name: can be anything, e.g. local tunnistamo
- Homepage URL: http://tunnistamo-backend:8000
- Authorization callback URL: http://tunnistamo-backend:8000/accounts/github/login/callback/

Save. You'll need the created **Client ID** and **Client Secret** for configuring tunnistamo in the next step.

### Install local tunnistamo

Clone https://github.com/City-of-Helsinki/tunnistamo/.

Follow the instructions for setting up tunnistamo locally. Before running `docker compose up` set the following settings in tunnistamo roots `docker-compose.env.yaml`:

- SOCIAL_AUTH_GITHUB_KEY: **Client ID** from the GitHub OAuth app
- SOCIAL_AUTH_GITHUB_SECRET: **Client Secret** from the GitHub OAuth app

After you've got tunnistamo running locally, ssh to the tunnistamo docker container:

`docker compose exec django bash`

and execute the following four commands inside your docker container:

```bash
./manage.py add_oidc_client -n helerm-api -t "code" -u http://localhost:8080/pysocial/complete/tunnistamo/ -i https://api.hel.fi/auth/helerm -m github -s dev -c
./manage.py add_oidc_client -n helerm-api-admin -t "code" -u http://localhost:8080/pysocial/complete/tunnistamo/ -i helerm-api-admin -m github -s dev -c
./manage.py add_oidc_client -n helerm-ui -t "id_token token" -u "http://localhost:3000/callback" "http://localhost:3000/renew" -i helerm-ui -m github -s dev
./manage.py add_oidc_api -n helerm -d https://api.hel.fi/auth -s email,profile -c https://api.hel.fi/auth/helerm
./manage.py add_oidc_api_scope -an helerm -c https://api.hel.fi/auth/helerm -n "helerm" -d "Lorem ipsum"
./manage.py add_oidc_client_to_api_scope -asi https://api.hel.fi/auth/helerm -c helerm-api-admin
./manage.py add_oidc_client_to_api_scope -asi https://api.hel.fi/auth/helerm -c helerm-ui
```

### Configure Tunnistamo to backend

Change the following configuration in `.docker/django/.env`

```
SOCIAL_AUTH_TUNNISTAMO_KEY=helerm-api-admin
SOCIAL_AUTH_TUNNISTAMO_SECRET=<helerm-api-admin client secret from Tunnistamo here>
SOCIAL_AUTH_TUNNISTAMO_OIDC_ENDPOINT=http://tunnistamo-backend:8000/openid
OIDC_API_TOKEN_AUTH_AUDIENCE=https://api.hel.fi/auth/helerm
OIDC_API_TOKEN_AUTH_ISSUER=http://tunnistamo-backend:8000/openid
```

## Code format

This project uses [Ruff](https://docs.astral.sh/ruff/) for code formatting and quality checking.

Basic `ruff` commands:

* lint: `ruff check`
* apply safe lint fixes: `ruff check --fix`
* check formatting: `ruff format --check`
* format: `ruff format`

[`pre-commit`](https://pre-commit.com/) can be used to install and
run all the formatting tools as git hooks automatically before a
commit.

## Git blame ignore refs

Project includes a `.git-blame-ignore-revs` file for ignoring certain commits from `git blame`.
This can be useful for ignoring e.g. formatting commits, so that it is more clear from `git blame`
where the actual code change came from. Configure your git to use it for this project with the
following command:

```shell
git config blame.ignoreRevsFile .git-blame-ignore-revs
```
