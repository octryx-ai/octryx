# The shared mailbox plugin's companion service (plugins/mail-inbox/README.md, "The mail bridge").
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements.txt
COPY mail_bridge/ mail_bridge/
RUN useradd --system --home /var/lib/mail-bridge --create-home bridge
USER bridge
EXPOSE 8443
CMD ["python", "-m", "mail_bridge"]
