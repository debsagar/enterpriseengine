// Reference side only. Names follow Palantir API conventions, display names follow Frappe.
import {defineObject, defineLink, defineSharedPropertyType} from "@osdk/maker";

const id = defineSharedPropertyType({
  apiName: "nativeId", displayName: "Native identifier", type: "string",
  description: "The document name within its source and type. This profile assumes one site per type."
});
const objects = {};
const labels = {};
function entity(name, description, fields, plural = name + "s") {
  labels[name] = {displayName: name, pluralDisplayName: plural};
  const properties = {name: id};
  for (const field of fields.split(" ")) {
    const [key, type = "string"] = field.split(":");
    properties[key] = {type};
  }
  objects[name] = defineObject({
    apiName: name.replaceAll(" ", ""), displayName: name, pluralDisplayName: plural,
    description, primaryKeyPropertyApiName: "name", titlePropertyApiName: "name", properties
  });
}

entity("Supplier", "Vendor from whom Norvale buys materials.", "supplierName supplierType");
entity("Supplier Quotation", "A vendor offer with a validity date. A later quote may replace it.", "supplier validTill:date");
entity("Purchase Order", "A purchasing document. Draft status alone cannot establish incoming supply.", "supplier status docstatus:integer scheduleDate:date");
entity("Purchase Receipt", "Records an inbound receipt. Received goods may still be quarantined.", "supplier status postingDate:date");
// Project each child with its parent document name. Never join headers by supplier alone.
entity("Purchase Order Line", "An ordered item and quantity on one purchase order.", "parentName itemCode qty:double uom");
entity("Purchase Receipt Line", "An individual receipt line can reference its original order line.", "parentName itemCode qty:double uom purchaseOrderItem");
entity("Customer", "Buyer of Norvale products.", "customerName");
entity("Sales Order", "Customer demand, distinct from shipment or payment.", "customer status deliveryDate:date");
entity("Item", "A material or product type, distinct from an individual batch.", "itemCode itemName stockUom");
entity("BOM", "Bill of materials defining an output item.", "item quantity:double uom");
entity("Work Order", "Production instruction tied to a particular bill of materials.", "productionItem bomNo salesOrder qty:double producedQty:double");
entity("Stock Entry", "Inventory movement. Only some entries are manufacturing transactions.", "workOrder bomNo purpose docstatus:integer postingDate:date", "Stock Entries");
entity("Batch", "A traceable material lot. Its identity does not imply quality release.", "item batchId", "Batches");
entity("Quality Inspection", "Quality assessment. A draft or failed inspection can exist for a batch.", "batchNo itemCode modified status workflowState");
entity("Norvale QMS Disposition", "Historical release or revocation for a specific inspection version. It does not move stock.", "inspection inspectionVersion disposition batchNo outputBatch itemCode lotQuantity:double lotUom approver specRevision");

function link(many, field, one, verb, inverse) {
  const side = (name, target, apiName) => ({
    object: objects[name], metadata: {apiName, ...labels[target], visibility: "NORMAL"}
  });
  defineLink({
    apiName: inverse, one: side(one, many, inverse), toMany: side(many, one, verb),
    manyForeignKeyProperty: field
  });
}

// See the frozen c0fe189 bindings in audit.py. Navigation does not authorize actions.
link("Supplier Quotation", "supplier", "Supplier", "offeredBy", "quotations");
link("Purchase Order", "supplier", "Supplier", "orderedFrom", "purchaseOrders");
link("Purchase Receipt", "supplier", "Supplier", "receivedFrom", "receipts");
link("Sales Order", "customer", "Customer", "orderedBy", "salesOrders");
link("BOM", "item", "Item", "makes", "billsOfMaterials");
link("Work Order", "productionItem", "Item", "produces", "productionOrders");
link("Work Order", "bomNo", "BOM", "usesRecipe", "workOrders");
link("Work Order", "salesOrder", "Sales Order", "servesDemand", "fulfillmentOrders");
link("Stock Entry", "workOrder", "Work Order", "recordsWork", "movements");
link("Stock Entry", "bomNo", "BOM", "usesRecipe", "recipeMovements");
link("Batch", "item", "Item", "lotOf", "batches");
link("Quality Inspection", "batchNo", "Batch", "examines", "inspections");
link("Quality Inspection", "itemCode", "Item", "assesses", "itemInspections");
link("Norvale QMS Disposition", "inspection", "Quality Inspection", "recordsDecisionFor", "dispositions");
link("Norvale QMS Disposition", "batchNo", "Batch", "inputLot", "inputDecisions");
link("Norvale QMS Disposition", "outputBatch", "Batch", "outputLot", "outputDecisions");
link("Norvale QMS Disposition", "itemCode", "Item", "coversItem", "itemDecisions");

link("Purchase Order Line", "parentName", "Purchase Order", "belongsToOrder", "orderLines");
link("Purchase Order Line", "itemCode", "Item", "ordersItem", "orderedLines");
link("Purchase Receipt Line", "parentName", "Purchase Receipt", "belongsToReceipt", "receiptLines");
link("Purchase Receipt Line", "itemCode", "Item", "receivesItem", "receivedLines");
link("Purchase Receipt Line", "purchaseOrderItem", "Purchase Order Line", "fulfillsLine", "fulfillments");
