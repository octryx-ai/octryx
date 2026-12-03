# The shared mailbox plugin's companion service (plugins/mail-inbox/README.md, "The mail bridge").
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY mail_bridge/ mail_bridge/
RUN useradd --system --home /var/lib/mail-bridge --create-home bridge
USER bridge
EXPOSE 8443
CMD ["python", "-m", "mail_bridge"]
