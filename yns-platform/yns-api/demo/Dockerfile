# The demo's API, worker, queue stand-in, seed and load test. Built from yns-platform/.
# The production image is ../Dockerfile, which copies app/ alone.
FROM python:3.11.18-slim@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d

ENV PYTHONUNBUFFERED=1

# The load test records the commit it measured. There is no repository in here, so
# this answers "unknown" instead of installing git.
RUN printf '#!/bin/sh\nexit 1\n' > /usr/local/bin/git && chmod +x /usr/local/bin/git

WORKDIR /srv/yns-api

COPY yns-api/requirements.txt yns-api/demo/constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt

# The queue stand-in reads the real queue's limits from these.
COPY infra/variables.tf infra/scheduler.tf /srv/infra/
COPY yns-api/alembic.ini ./
COPY yns-api/migrations migrations
# The load test refuses any database but its own with this file.
COPY yns-api/tests/__init__.py tests/
COPY yns-api/tests/integration/__init__.py yns-api/tests/integration/local_db.py tests/integration/
COPY yns-api/scripts scripts
COPY yns-api/app app
COPY yns-api/demo demo
