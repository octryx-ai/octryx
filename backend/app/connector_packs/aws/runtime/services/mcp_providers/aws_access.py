"""When a Workspace's AWS account may be read over MCP: with its own credentials, or the admin's opt-in."""

from typing import Any

from ...tools.visibility import connector_activation_decision
from .contract import DEACTIVATED, NOT_CONFIGURED, ProviderAccess, has_content

PLATFORM_CREDENTIALS_OPT_IN = "allow_platform_credentials"
CREDENTIALS_REQUIRED = "aws_credentials_required"


def activation(config: dict[str, Any]) -> str | None:
    active, reason, _evidence = connector_activation_decision("aws", config)
    if reason == DEACTIVATED:
        return DEACTIVATED
    if not active:
        return NOT_CONFIGURED
    own_keys = has_content(config.get("aws_access_key_id")) and has_content(config.get("aws_secret_access_key"))
    if own_keys or has_content(config.get("aws_role_arn")) or config.get(PLATFORM_CREDENTIALS_OPT_IN) is True:
        return None
    return CREDENTIALS_REQUIRED  # never boto3's host default chain or a host profile without the opt-in


def platform_opt_in(config: dict[str, Any]) -> str | None:
    # Only the admin opt-in admitted it: the call has no credentials of its own.
    without_opt_in = {**config, PLATFORM_CREDENTIALS_OPT_IN: False}
    return PLATFORM_CREDENTIALS_OPT_IN if activation(without_opt_in) == CREDENTIALS_REQUIRED else None


ACCESS = ProviderAccess(
    activation=activation,
    refusals={CREDENTIALS_REQUIRED: (
        "AWS over MCP needs this Workspace's own access key id and secret access key or an aws_role_arn; "
        "the platform's credentials need the admin opt-in allow_platform_credentials on the AWS connector.")},
    never_served=frozenset({
        "aws_action_operation", "start_aws_ec2_instances", "stop_aws_ec2_instances",
        "start_aws_codepipeline_execution", "get_aws_ec2_logs", "get_aws_lambda_logs",
    }),
    platform_opt_in=platform_opt_in,
)
