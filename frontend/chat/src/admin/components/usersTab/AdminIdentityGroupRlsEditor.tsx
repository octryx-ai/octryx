import { useEffect, useMemo, useState } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import type { AdminIdentityGroupRow } from "./identityTypes";

type RlsAttribute = { key: string; value: string };

type AdminIdentityGroupRlsEditorProps = {
  group: AdminIdentityGroupRow;
  loading: boolean;
  onSave: (attributes: RlsAttribute[]) => void;
};

function normalizeRows(attributes: RlsAttribute[]): RlsAttribute[] {
  return attributes.length > 0 ? attributes : [{ key: "", value: "" }];
}

export function AdminIdentityGroupRlsEditor({
  group,
  loading,
  onSave,
}: AdminIdentityGroupRlsEditorProps) {
  const locale = useLocale();
  const initialRows = useMemo(
    () => normalizeRows(group.rls_attributes || []),
    [group.rls_attributes],
  );
  const [rows, setRows] = useState<RlsAttribute[]>(initialRows);
  useEffect(() => {
    setRows(initialRows);
  }, [initialRows]);

  const setRowField = (
    index: number,
    field: keyof RlsAttribute,
    value: string,
  ) => {
    setRows((current) =>
      current.map((row, rowIndex) =>
        rowIndex === index ? { ...row, [field]: value } : row,
      ),
    );
  };
  const removeRow = (index: number) => {
    setRows((current) =>
      normalizeRows(current.filter((_, rowIndex) => rowIndex !== index)),
    );
  };
  const cleanedRows = rows
    .map((row) => ({ key: row.key.trim(), value: row.value.trim() }))
    .filter((row) => row.key || row.value);
  const summary = group.rls_attributes?.length
    ? group.rls_attributes
        .map((attribute) => `${attribute.key}=${attribute.value}`)
        .join(", ")
    : t(locale, "No data access attributes", "Keine Datenzugriffsattribute");

  return (
    <details className="admin-users__rls-editor">
      <summary>{summary}</summary>
      <div className="admin-users__rls-rows">
        {rows.map((row, index) => (
          <RlsRow key={`${group.id}:${index}`} row={row} index={index} groupName={group.name}
            removable={!(rows.length === 1 && !row.key && !row.value)} setRowField={setRowField} removeRow={removeRow} />
        ))}
      </div>
      <RlsEditorActions loading={loading} onAdd={() =>
        setRows((current) => [...current, { key: "", value: "" }])
      } onSave={() => onSave(cleanedRows)} />
      <p className="admin-panel__hint">
        {t(locale, "Managed database row-level security (RLS) rules can reference these as",
          "Regeln für die Zeilensicherheit (RLS) verwalteter Datenbanken können diese Attribute verwenden, z. B. als")} <code>$group.rls.tenantid</code>{" "}
        {t(locale, "to limit which rows members see.", "– so sehen Mitglieder nur bestimmte Zeilen.")}
      </p>
    </details>
  );
}

// One attribute: its key and value inputs and Remove (off while it is the only, empty row).
function RlsRow({ row, index, groupName, removable, setRowField, removeRow }: {
  row: RlsAttribute;
  index: number;
  groupName: string;
  removable: boolean;
  setRowField: (index: number, field: keyof RlsAttribute, value: string) => void;
  removeRow: (index: number) => void;
}) {
  const locale = useLocale();
  return (
    <div className="admin-users__rls-row">
      <input
        className="connector-field__input"
        value={row.key}
        onChange={(event) =>
          setRowField(index, "key", event.target.value)
        }
        placeholder="tenantid"
        aria-label={t(locale, `Data access attribute key ${index + 1} for ${groupName}`, `Schlüssel des Datenzugriffsattributs ${index + 1} für ${groupName}`)}
      />
      <input
        className="connector-field__input"
        value={row.value}
        onChange={(event) =>
          setRowField(index, "value", event.target.value)
        }
        placeholder="11"
        aria-label={t(locale, `Data access attribute value ${index + 1} for ${groupName}`, `Wert des Datenzugriffsattributs ${index + 1} für ${groupName}`)}
      />
      <button
        type="button"
        className="admin-users__table-action"
        onClick={() => removeRow(index)}
        disabled={!removable}
      >
        {t(locale, "Remove", "Entfernen")}
      </button>
    </div>
  );
}

function RlsEditorActions({ loading, onAdd, onSave }: { loading: boolean; onAdd: () => void; onSave: () => void }) {
  const locale = useLocale();
  return (
    <div className="admin-inline-actions">
      <button
        type="button"
        className="admin-panel__action-btn"
        onClick={onAdd}
      >
        {t(locale, "Add attribute", "Attribut hinzufügen")}
      </button>
      <button
        type="button"
        className="admin-panel__action-btn admin-panel__action-btn--primary"
        onClick={onSave}
        disabled={loading}
      >
        {loading ? t(locale, "Saving...", "Wird gespeichert…") : t(locale, "Save attributes", "Attribute speichern")}
      </button>
    </div>
  );
}
