"""Provider activation and tool policy metadata."""

CONFIG_KEYS = {
    "ldap": (
        "ldap_server_url",
        "ldap_bind_dn",
        "ldap_bind_password",
        "ldap_base_dn",
        "ldap_user_base_dn",
        "ldap_group_base_dn",
        "ldapsearch_binary",
        "ldap_mode",
        "ldap_uid_attribute",
        "ldap_email_attribute",
        "ldap_display_name_attribute",
        "ldap_group_name_attribute",
        "ldap_membership_attribute",
        "ldap_user_filter",
        "ldap_group_filter",
    )
}

OWNERS = {
    "check_membership": "ldap",
    "get_groups": "ldap",
    "search_user": "ldap",
    "sync_users": "ldap",
    "user_provisioning": "ldap",
}

SHARED_TOOLS = ("check_membership", "get_groups", "search_user", "sync_users", "user_provisioning")

LABELS = {'ldap': 'LDAP'}
