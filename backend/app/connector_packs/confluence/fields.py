from app.services.confluence_connector.rules import validate_page_rules


def validate(name, value):
    if name == "confluence_allowed_pages":
        validate_page_rules(value)
