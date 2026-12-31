"""Provider contributions. Importing this manifest opens no connections."""

from octryx_connectors.provider import Extension, Provider

PROVIDER = Provider(
    extensions=(
        Extension("tools.policy", "policy"),
        Extension("tools.catalog", "catalog"),
        Extension("tools.definitions", "definitions"),
        Extension("connections.settings", "settings"),
    ),
    key="ldap",
    label="LDAP / Active Directory",
    connection_test="app.services.connector_test_service:test_ldap_connection",
    order=25,
    preset="app.connector_packs.ldap.settings:PRESET",
    tools=(
        (1029, "search_user", "app.tools.connectors.ldap:SearchLdapUserTool"),
        (1030, "get_groups", "app.tools.connectors.ldap:GetLdapGroupsTool"),
        (1031, "check_membership", "app.tools.connectors.ldap:CheckLdapMembershipTool"),
        (1032, "sync_users", "app.tools.connectors.ldap:SyncLdapUsersTool"),
        (1033, "user_provisioning", "app.tools.connectors.ldap:LdapUserProvisioningTool"),
    ),
)
