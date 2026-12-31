"""Provider activation and tool policy metadata."""

ALIASES = {"aws": ("amazon-web-services", "amazon_web_services", "aws")}

CONFIG_KEYS = {
    "aws": (
        "aws_region",
        "aws_default_region",
        "aws_account_id",
        "aws_profile",
        "aws_assume_role_arn",
        "aws_role_arn",
        "aws_enabled",
        "aws_allowed_services",
        "eks_cluster_name",
    )
}

OWNERS = {
    "list_aws_eks_clusters": "aws",
    "aws_read_operation": "aws",
    "aws_action_operation": "aws",
    "aws_config_query": "aws",
    "aws_cost_topology_report": "aws",
    "aws_topology_snapshot": "aws",
    "aws_topology_diff": "aws",
    "aws_runtime_vs_iac_drift": "aws",
    "aws_security_posture_summary": "aws",
    "aws_network_path_analyzer": "aws",
    "aws_exposure_map": "aws",
    "aws_deployment_timeline": "aws",
    "aws_incident_evidence_bundle": "aws",
    "aws_well_architected_assessment": "aws",
    "aws_trusted_advisor_summary": "aws",
    "list_aws_cloudwatch_alarms": "aws",
    "list_aws_ec2_instances": "aws",
    "start_aws_ec2_instances": "aws",
    "stop_aws_ec2_instances": "aws",
    "get_aws_ec2_logs": "aws",
    "list_aws_rds_instances": "aws",
    "get_aws_rds_metrics": "aws",
    "get_aws_rds_slow_queries": "aws",
    "list_aws_lambda_functions": "aws",
    "get_aws_lambda_logs": "aws",
    "invoke_aws_lambda": "aws",
    "search_aws_cloudtrail_events": "aws",
    "get_aws_cost_by_service": "aws",
    "list_aws_codepipelines": "aws",
    "get_aws_codepipeline_state": "aws",
    "list_aws_codepipeline_executions": "aws",
    "start_aws_codepipeline_execution": "aws",
    "list_aws_waf_web_acls": "aws",
    "get_aws_waf_web_acl": "aws",
}

WRITES = ("invoke_aws_lambda", "start_aws_codepipeline_execution", "start_aws_ec2_instances", "stop_aws_ec2_instances")

LIST_FIELDS = {"aws_allowed_services": ()}

LABELS = {'aws': 'AWS'}

FAMILIES = {'aws_deployment_timeline': 'ci_deploy'}

BREAKER_TERMS = (14, ('aws',))
