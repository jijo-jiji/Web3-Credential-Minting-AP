import { IMPORT_COLUMNS, type ImportColumn } from "@/lib/types";

interface Row {
  /** The row's number in the spreadsheet. */
  row: number;
  values: Record<ImportColumn, string>;
  /** Why the row is or would be rejected, or "". */
  note: string;
}

/**
 * The file's rows as they are in the file, for the preview and the rejected rows (UC004).
 * Values are shown as text, unformatted, so the operator sees exactly what the file holds.
 * It scrolls sideways on a narrow screen.
 */
export function ImportTable({ caption, rows, noteHeading }: { caption: string; rows: Row[]; noteHeading: string }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <caption className="visually-hidden">{caption}</caption>
        <thead>
          <tr>
            <th scope="col">Row</th>
            {IMPORT_COLUMNS.map((column) => (
              <th key={column} scope="col" className="mono">
                {column}
              </th>
            ))}
            <th scope="col">{noteHeading}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.row} className={row.note ? "row-problem" : undefined}>
              <td>{row.row}</td>
              {IMPORT_COLUMNS.map((column) => (
                <td key={column}>{row.values[column] ?? ""}</td>
              ))}
              <td>{row.note || <span className="muted">OK</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
