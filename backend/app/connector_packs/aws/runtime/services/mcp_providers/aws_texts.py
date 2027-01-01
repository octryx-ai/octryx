"""Descriptions of the AWS tools on the Knowledge MCP."""

from .contract import ProviderTexts

TEXTS = ProviderTexts(subject="AWS account", tools={
    "list_aws_eks_clusters": "List the EKS clusters in the Workspace's AWS account and region.",
    "list_aws_ec2_instances": "List the EC2 instances in the Workspace's AWS account and region.",
    "list_aws_rds_instances": "List the RDS instances in the Workspace's AWS account and region.",
    "list_aws_cloudwatch_alarms": "List the CloudWatch alarms in the Workspace's AWS account and region.",
    "aws_read_operation": (
        "Run one constrained read-only AWS CLI operation (list/describe/get; secret reads and mutations are "
        "refused) of a service the Workspace allows (aws_allowed_services). arguments: an object with "
        "snake_case/kebab-case keys, or an argv array."
    ),
    "aws_topology_snapshot": (
        "A bounded, diagram-ready AWS topology graph (nodes, edges, evidence, warnings) of the Workspace's "
        "allowed services and regions. diagram_detail: compact|full."
    ),
})
