import { Invoice, fieldHint, fieldText } from "@/lib/api";

export default function LineItemsTable({ invoice, processing = false }: { invoice?: Invoice; processing?: boolean }) {
  const lineItems = invoice?.line_items ?? [];
  const currency = fieldText(invoice?.currency);

  return (
    <div className="line-items">
      <div className="line-items-heading">
        <div>
          <p className="eyebrow">STRUCTURED DATA</p>
          <h3>Line items <span className="count">{lineItems.length}</span></h3>
        </div>
      </div>
      {processing ? (
        <p className="empty-inline">Line items will appear when extraction finishes.</p>
      ) : lineItems.length === 0 ? (
        <p className="empty-inline">No line items were extracted for this document.</p>
      ) : (
        <div className="line-item-table-wrap">
          <table className="line-item-table">
            <thead>
              <tr>
                <th>Description</th>
                <th>Qty</th>
                <th>Unit price</th>
                <th>Amount{currency !== "—" ? ` (${currency})` : ""}</th>
              </tr>
            </thead>
            <tbody>
              {lineItems.map((item, index) => (
                <tr key={`${index}-${fieldText(item.description)}`}>
                  <td title={fieldHint(item.description)}>{fieldText(item.description)}</td>
                  <td title={fieldHint(item.quantity)}>{fieldText(item.quantity)}</td>
                  <td title={fieldHint(item.unit_price)}>{fieldText(item.unit_price)}</td>
                  <td title={fieldHint(item.amount)}>{fieldText(item.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
