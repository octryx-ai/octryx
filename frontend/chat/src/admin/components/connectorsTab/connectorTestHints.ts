import { presentation } from "../../../providers/presentation";
// What to do about a coded failure of a connection test, by the backend's fixed `auth_code`.

export const TEST_CODE_HINTS: Record<string, string> = {
  oidc_token_endpoint_unreachable:
    "The token endpoint could not be reached. Check the token endpoint URL and that the egress policy allows its host.",
  oidc_token_endpoint_redirect:
    "The token endpoint answered with a redirect. Enter the final token endpoint URL; the client secret is never sent to a redirect target.",
  oidc_invalid_client:
    "The identity provider refused the client. Check the client id, the client secret and the client authentication method.",
  oidc_unauthorized_client:
    "The identity provider does not allow this client to use client credentials. Enable the client credentials grant for it in the identity provider.",
  oidc_token_url_invalid:
    "The token endpoint URL cannot be used. Enter the full https URL of the token endpoint, without user name, password or fragment.",
  oidc_bad_response:
    "The token endpoint answered without an access token. Check that the URL is the token endpoint of your identity provider.",
  // OAuth with the password grant.
  ...presentation("oauthHints"),
  oauth_token_endpoint_redirect:
    "The token URL answered with a redirect. Enter the final token URL; credentials are never sent to a redirect target.",
  oauth_bad_response:
    "The token URL answered without an access token. Check that it is the instance's OAuth token endpoint.",
  connector_unauthorized:
    "The identity provider issued a token, but the target system refused it. The technical user may lack access in the target system.",
};

export const GERMAN_TEST_CODE_HINTS: Record<string, string> = {
  oidc_token_endpoint_unreachable:
    "Der Token-Endpunkt ist nicht erreichbar. Prüfen Sie seine URL und ob die Egress-Richtlinie den Host erlaubt.",
  oidc_token_endpoint_redirect:
    "Der Token-Endpunkt antwortet mit einer Weiterleitung. Geben Sie die endgültige URL ein; das Client-Secret wird nie an ein Weiterleitungsziel gesendet.",
  oidc_invalid_client:
    "Der Identitätsanbieter hat den Client abgelehnt. Prüfen Sie Client-ID, Client-Secret und die Methode der Client-Authentifizierung.",
  oidc_unauthorized_client:
    "Der Identitätsanbieter erlaubt diesem Client keine Client Credentials. Aktivieren Sie dort den Client-Credentials-Grant für den Client.",
  oidc_token_url_invalid:
    "Die URL des Token-Endpunkts ist nicht verwendbar. Geben Sie die vollständige https-URL ohne Benutzername, Passwort oder Fragment ein.",
  oidc_bad_response:
    "Der Token-Endpunkt hat kein Zugriffstoken geliefert. Prüfen Sie, ob die URL der Token-Endpunkt Ihres Identitätsanbieters ist.",
  ...presentation("oauthHintsDe"),
  oauth_token_endpoint_redirect:
    "Die Token-URL antwortet mit einer Weiterleitung. Geben Sie die endgültige Token-URL ein; Zugangsdaten werden nie an ein Weiterleitungsziel gesendet.",
  oauth_bad_response:
    "Die Token-URL hat kein Zugriffstoken geliefert. Prüfen Sie, ob sie der OAuth-Token-Endpunkt der Instanz ist.",
  connector_unauthorized:
    "Der Identitätsanbieter hat ein Token ausgestellt, das Zielsystem hat es aber abgelehnt. Möglicherweise fehlt dem technischen Benutzer dort der Zugriff.",
};
