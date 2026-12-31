"""Provider activation and tool policy metadata."""

OWNERS = {"list_jenkins_builds": "jenkins"}

SHARED_TOOLS = ("list_jenkins_builds",)

LIST_FIELDS = {"jenkins_allowed_jobs": ("job_name",)}

LABELS = {'jenkins': 'Jenkins'}

FAMILIES = {'list_jenkins_builds': 'ci_deploy'}
