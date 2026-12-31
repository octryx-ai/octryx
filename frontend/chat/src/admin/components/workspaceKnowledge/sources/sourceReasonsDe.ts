import { presentation } from "../../../../providers/presentation";
// German words of the fixed sync reason codes; the English ones live in features/workspaceKnowledge
// (connectorReasons, sourceReleasesContract, sourcePageTree, rest/restSourceRefusals). A unit test keeps the
// codes in step.
export const REASON_DE: Record<string, string> = {
  restricted_acl: "zurückgehalten: im Quellsystem eingeschränkt",
  acl_unresolved: "fehlgeschlagen: Leseberechtigte konnten nicht ermittelt werden",
  removed_at_source: "im Quellsystem entfernt",
  source_unauthorized: "das Quellsystem hat die Zugangsdaten der Verbindung abgelehnt",
  source_not_found: "im Quellsystem nicht gefunden",
  source_rate_limited: "das Quellsystem hat die Anfragen begrenzt; später erneut ausführen",
  source_unavailable: "das Quellsystem ist nicht erreichbar",
  source_contract_violation: "das Quellsystem hat in einem unerwarteten Format geantwortet",
  listing_stalled: "die Auflistung der Quelle kam nicht voran",
  connection_not_available: "die Verbindung ist für diesen Workspace nicht verfügbar",
  source_connection_not_granted:
    "diese Verbindung ist für diesen Workspace nicht freigegeben: ein Plattform-Admin gibt sie unter Admin › Verbindungen frei (Verbindung öffnen, diesen Workspace unter Workspaces ankreuzen)",
  connection_disabled: "die Verbindung ist deaktiviert",
  connection_use_disabled: "die Nutzung dieser Verbindung ist ausgeschaltet",
  repository_not_on_connection_host: "das Repository liegt nicht auf dem Host der Verbindung",
  connection_choice_required: "mehrere Verbindungen können dieses Repository lesen: eine davon in den Einstellungen der Quelle wählen (Bearbeiten)",
  git_token_invalid: "Bitbucket hat das Git-Zugriffstoken abgelehnt (unbekannt, abgelaufen oder widerrufen)",
  git_token_wrong_repository: "das Git-Zugriffstoken gilt nicht für dieses Repository: es für dieses Repository oder dessen Projekt erstellen",
  git_token_not_supported: "ein Git-Zugriffstoken gilt nur für ein Bitbucket-Data-Center-Repository aus einer Verbindung",
  own_connection_incomplete:
    "die eigene Verbindung dieses Workspace ist unvollständig: URL, Anmeldeart und Zugangsdaten setzen (Workspace-Einstellungen → Verbindungen) oder die globale Verbindung verwenden",
  connection_not_configured:
    "keine aktive Verbindung: zuerst den Konnektor dieser Quelle im Workspace einrichten (URL und Zugangsdaten)",
  parser_not_configured: "die Sandbox des Dokumentparsers ist nicht konfiguriert, daher können keine Seiten aufgenommen werden",
  connection_not_configured_for_scope:
    "keine Verbindung bedient diesen Bereich, dieses Projekt oder diese Tabelle: an eine benannte Verbindung binden oder in der Standardverbindung erlauben",
  scope_spans_connections:
    "die Projekte oder Tabellen werden von verschiedenen Verbindungen bedient: je Verbindung eine Quelle einrichten",
  connection_pin_mismatch:
    "die Quelle ist an eine Verbindung gebunden, die nicht alle Bereiche, Projekte oder Tabellen bedient oder nicht mehr existiert: passende Verbindung wählen oder Bindung aufheben",
  connection_pin_unknown:
    "die gebundene Verbindung steht diesem Workspace nicht zur Verfügung: eine aus der Liste wählen oder die Bindung aufheben",
  scope_not_allowed:
    "ein Bereich (oder der Bereich eines Seitenbaums), ein Projekt oder eine Tabelle ist in der Verbindung nicht erlaubt",
  egress_refused:
    "ausgehende Verbindung durch die Egress-Richtlinie abgelehnt (egress_refused): der Host der Verbindung ist nicht öffentlich, daher wurde keine Anfrage gesendet",
  run_in_progress: "für diese Quelle läuft bereits eine Synchronisierung",
  connector_paused: "die Quelle ist pausiert; zum Ausführen fortsetzen",
  workspace_inactive: "der Workspace ist gelöscht oder archiviert; seine Quellen können weder konfiguriert noch ausgeführt werden",
  invalid_request: "die Aufnahme hat das Element abgelehnt",
  unsupported_media_type: "der Inhaltstyp des Elements wird nicht unterstützt",
  needs_configuration: "der Wissensspeicher ist nicht konfiguriert",
  unavailable: "der Wissensspeicher ist nicht verfügbar",
  limit_exceeded: "das Element überschreitet die Größenbegrenzung",
  contract_violation: "eine abhängige Wissenskomponente ist fehlgeschlagen",
  denied: "Zugriff verweigert",
  not_found: "nicht gefunden",
  repository_too_large: "das Repository überschreitet die konfigurierten Datei- oder Größengrenzen",
  repository_empty: "leeres Repository, bereit für den ersten Commit; es gibt noch nichts zu synchronisieren",
  snapshot_upload_required: "Dateien kommen mit einem Upload des Launchers",
  path_too_long: "übersprungen: der Dateipfad ist zu lang",
  excluded: "durch die Ein- oder Ausschlussmuster ausgeschlossen",
  skipped_binary: "übersprungen: Binärdatei",
  skipped_too_large: "übersprungen: größer als die Grenze pro Datei",
  skipped_unsupported_path: "übersprungen: der Dateipfad wird nicht unterstützt",
  skipped_empty: "übersprungen: die Datei ist leer",

  release_block_invalid: "der Releases-Block hat einen unbekannten Schlüssel oder Aufbau",
  ...presentation("syncReasonsDe"),
  release_project_not_in_scope: "das Projekt gehört nicht zu den Projektschlüsseln dieser Quelle",
  release_product_invalid: "kein Produktschlüssel (Kleinbuchstaben, Ziffern, Bindestriche; ein Produkt)",
  release_list_invalid: "muss eine Liste von Werten sein",
  release_too_many_values: "zu viele Werte für diese Liste",
  release_value_invalid: "ein Wert ist leer oder enthält Steuerzeichen",
  release_value_too_long: "ein Wert ist länger, als der Server erlaubt",
  release_section_invalid: "der Abschnitt hat einen unbekannten Schlüssel oder Aufbau",
  release_section_title_invalid: "der Titel des Abschnitts ist leer oder zu lang",
  release_section_without_match: "ein Abschnitt braucht mindestens einen Vorgangstyp oder ein Label",
  release_product_not_configured: "noch ist kein Projekt einem Produkt zugeordnet, daher wird kein Release synchronisiert",
  client_required: "erforderlich",
  client_invalid_format: "ungültiges Format",
  client_duplicate: "bereits in der Liste",

  page_trees_invalid: "die Seitenbäume sind keine Liste aus Bereichsschlüsseln und Stammseiten-IDs (höchstens 20)",
  page_tree_root_invalid: "die Stammseiten-ID eines Seitenbaums ist keine Seiten-ID (die Nummer der Seite, bis zu 20 Ziffern)",
  page_tree_duplicate: "dieselbe Stammseite ist doppelt aufgeführt",
  page_tree_in_listed_space: "ein Seitenbaum liegt in einem Bereich, den die Quelle bereits ganz synchronisiert; Baum oder Bereich entfernen",

  rest_source_visibility_admin_only: "nur ein Plattform-Admin kann eine REST-Quelle für den ganzen Workspace sichtbar machen",
  custom_rest_definition_unavailable: "diese REST-API ist nicht aktiv; unter Verbindungen › REST-APIs aktivieren",
  custom_rest_no_connection: "diese REST-API hat keine Verbindung für diesen Workspace; unter Verbindungen › REST-APIs hinzufügen",
  custom_rest_operation_unavailable: "diese Operation ist in der API nicht aktiviert; eine andere wählen",
  custom_rest_operation_not_a_read: "eine Quelle liest mit einer Leseoperation; eine Leseoperation wählen",
  custom_rest_role_required: "die Berechtigungen dieser Operation sind eingegrenzt; die Rolle wählen, mit der gelesen wird",
  custom_rest_role_not_granted: "diese Rolle hat in diesem Workspace keine Berechtigung für die Operation; eine berechtigte Rolle wählen",
  custom_rest_detail_param_required: "das Argument der Detailoperation wählen, das die ID des Datensatzes erhält",
  custom_rest_detail_operation_required: "die Leseoperation wählen, die einen einzelnen Datensatz liefert",
  custom_rest_since_param_unknown: "die Listenoperation hat dieses Argument nicht; ein vorhandenes wählen oder leer lassen",
  custom_rest_version_required: "Aktualisiert oder Version zuordnen: eine Synchronisierung liest nur geänderte Datensätze neu",
  custom_rest_invalid_arguments: "Argumente sind Namen mit kurzen einzeiligen Werten (höchstens 20)",
  custom_rest_too_large: "die Konfiguration ist zu groß; Argumente entfernen oder Pfade kürzen",
  custom_rest_unknown_field: "der Server kennt eine der Einstellungen nicht; Seite neu laden und erneut versuchen",
  custom_rest_object_required: "der Server hat den Aufbau der Konfiguration nicht akzeptiert; Seite neu laden und erneut versuchen",
  custom_rest_invalid_path: "ein zugeordnetes Feld braucht einen Punktpfad wie fields.summary",
  custom_rest_field_required: "ein Pflichtfeld der Zuordnung fehlt",
  custom_rest_detail_out_of_scope: "der Ergebnisfilter der Rolle hat das Detail des Datensatzes abgelehnt",
  custom_rest_cursor_too_long: "die Adresse der nächsten Seite der API ist zu lang zum Speichern",
  custom_rest_not_granted: "die Rolle hat keine Berechtigung für die Operation",
  custom_rest_scope_violation: "der Aufruf würde den Datenbereich der Rolle verlassen",
  custom_rest_egress_refused: "die Adresse der API wird durch die Egress-Richtlinie abgelehnt",
};

/** Titles and texts of the policy notices of a run (runReasonNotice), by the same code. */
export const REASON_NOTICE_DE: Record<string, { title: string; text: string }> = {
  egress_refused: {
    title: "Ausgehende Verbindung durch die Egress-Richtlinie abgelehnt",
    text: "Der Host der Verbindung verweist auf eine Loopback-, Link-Local-, private oder Metadaten-Adresse oder lässt sich nicht "
      + "auflösen, daher wurde keine Anfrage gesendet. Die Verbindung des Workspace auf einen öffentlichen Host einstellen.",
  },
  own_connection_incomplete: {
    title: "Die eigene Verbindung dieses Workspace ist unvollständig",
    text: "Der Workspace nutzt für diese Quelle eine eigene Verbindung, aber URL, Anmeldeart oder Zugangsdaten fehlen, daher wurde "
      + "nichts gelesen. Unter Workspace-Einstellungen → Verbindungen vervollständigen oder auf die globale Verbindung umstellen.",
  },
};
