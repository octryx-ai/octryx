PRESET = {
    "label": "Postgres",
    "description": (
        'PostgreSQL connection settings and schema allowlist for database-focused '
        'troubleshooting and reporting workflows.'
    ),
    "fields": [
        "postgres_host",
        "postgres_port",
        "postgres_database",
        "postgres_username",
        "postgres_password",
        "postgres_sslmode",
        "postgres_allowed_schemas",
    ],
    "secret_fields": ["postgres_password"],
    "tools": [],
    "example": {
        "postgres_host": "db.example.internal",
        "postgres_port": 5432,
        "postgres_database": "sample-app",
        "postgres_username": "readonly_user",
        "postgres_password": "postgres-password",
        "postgres_sslmode": "require",
        "postgres_allowed_schemas": ["public", "demo_shop"],
    },
}
