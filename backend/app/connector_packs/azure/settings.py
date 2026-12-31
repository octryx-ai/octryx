from app.connector_packs.settings import _cloud_tools

PRESET = {
    "label": "Azure",
    "description": (
        'Azure tenant and subscription access for VM operations, Monitor alerts/metrics, AKS '
        'and Cost Management.'
    ),
    "fields": [
        "azure_tenant_id",
        "azure_client_id",
        "azure_client_secret",
        "azure_subscription_ids",
        "azure_web_url",
    ],
    "secret_fields": ["azure_client_secret"],
    "tools": _cloud_tools("azure"),
    "example": {
        "azure_tenant_id": "tenant-id",
        "azure_client_id": "client-id",
        "azure_client_secret": "client-secret",
        "azure_subscription_ids": ["sub-prod", "sub-shared"],
        # The portal base, with the tenant (#@tenant); optional, enables source links.
        "azure_web_url": "https://portal.azure.com/#@sample.onmicrosoft.com",
    },
}
