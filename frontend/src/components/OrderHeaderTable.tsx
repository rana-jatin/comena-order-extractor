import { Fragment } from "react";
import type { OrderHeader, OrderHeaderFieldName } from "../api/types";
import { FIELD_LABELS, type FieldPath } from "../utils/fieldPaths";
import { EditableCell } from "./EditableCell";
import styles from "./OrderHeaderTable.module.css";

interface OrderHeaderTableProps {
  header: OrderHeader;
  onChange: (path: FieldPath, value: string) => void;
  onRevert: (path: FieldPath) => void;
  onConfirm: (path: FieldPath, confirmed: boolean) => void;
  onActivate: (path: FieldPath | null) => void;
  readOnly?: boolean;
  fieldErrors: Record<string, string>;
}

const ROWS: OrderHeaderFieldName[] = [
  "customer_name",
  "po_number",
  "requested_ship_to",
  "order_date",
  "currency",
];

export function OrderHeaderTable({
  header,
  onChange,
  onRevert,
  onConfirm,
  onActivate,
  readOnly,
  fieldErrors,
}: OrderHeaderTableProps) {
  return (
    <div className={styles.grid}>
      {ROWS.map((key) => {
        const path = `order_header.${key}`;
        return (
          <Fragment key={key}>
            {/* Visual only. The cell is a CSS-grid sibling, not a form control,
                so there is no label relationship to infer — EditableCell names
                itself via aria-label instead. */}
            <span className={styles.label} aria-hidden="true">
              {FIELD_LABELS[key]}
            </span>
            <EditableCell
              path={path}
              field={header[key]}
              onChange={onChange}
              onRevert={onRevert}
              onConfirm={onConfirm}
              onActivate={onActivate}
              readOnly={readOnly}
              errorMessage={fieldErrors[path]}
            />
          </Fragment>
        );
      })}
    </div>
  );
}
