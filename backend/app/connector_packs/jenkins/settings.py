PRESET = {
    "label": "Jenkins",
    "description": (
        'Jenkins base URL, credentials and optional job/folder allowlist for CI/CD automation '
        'and build inspection.'
    ),
    "fields": [
        "jenkins_url",
        "jenkins_username",
        "jenkins_token",
        "jenkins_allowed_jobs",
    ],
    "secret_fields": ["jenkins_token"],
    "tools": [],
    "example": {
        "jenkins_url": "https://jenkins.example.com",
        "jenkins_username": "ci-user",
        "jenkins_token": "jenkins-api-token",
        "jenkins_allowed_jobs": [
            {"job_name": "sample/build-main", "enabled": True},
            {"job_name": "sample/deploy-prod", "enabled": False},
        ],
    },
}
