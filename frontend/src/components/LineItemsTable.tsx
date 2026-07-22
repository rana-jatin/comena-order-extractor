import type { LineItem, LineItemFieldName } from "../api/types";
import { FIELD_LABELS, type FieldPath } from "../utils/fieldPaths";
import { EditableCell } from "./EditableCell";
import styles from "./LineItemsTable.module.css";

interface LineItemsTableProps {
  lineItems: LineItem[];
  onChange: (path: FieldPath, value: string) => void;
  onRevert: (path: FieldPath) => void;
  onConfirm: (path: FieldPath, confirmed: boolean) => void;
  onActivate: (path: FieldPath | null) => void;
  readOnly?: boolean;
  fieldErrors: Record<string, string>;
}

const COLUMNS: LineItemFieldName[] = [
  "sku",
  "description",
  "quantity",
  "unit",
  "requested_delivery_date",
  "customer_ref",
];

export function LineItemsTable({
  lineItems,
  onChange,
  onRevert,
  onConfirm,
  onActivate,
  readOnly,
  fieldErrors,
}: LineItemsTableProps) {
  return (
    <div className={styles.wrapper} tabIndex={0} role="region" aria-label="Line items">
      <table className={styles.table}>
        <caption className="visually-hidden">
          Extracted order line items. Each cell can be edited; the badge beside it shows the
          model&apos;s confidence.
        </caption>
        <thead>
          <tr>
            <th scope="col">#</th>
            {COLUMNS.map((key) => (
              <th key={key} scope="col">
                {FIELD_LABELS[key]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {lineItems.map((item, index) => (
            <tr key={index}>
              <th scope="row" className={styles.lineNo}>
                {item.line_no}
              </th>
              {COLUMNS.map((key) => {
                const path = `line_items[${index}].${key}`;
                return (
                  // data-label drives the stacked card layout below 640px, where
                  // the header row is hidden and each cell prints its own name.
                  <td key={key} data-label={FIELD_LABELS[key]}>
                    <EditableCell
                      path={path}
                      field={item[key]}
                      onChange={onChange}
                      onRevert={onRevert}
                      onConfirm={onConfirm}
                      onActivate={onActivate}
                      readOnly={readOnly}
                      errorMessage={fieldErrors[path]}
                    />
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
