export interface SampleEmail {
  id: string;
  label: string;
  description: string;
  body: string;
}

export const SAMPLE_EMAILS: SampleEmail[] = [
  {
    id: "clean-en",
    label: "Clean English PO",
    description: "Explicit SKUs, quantities, full header",
    body: `Subject: Purchase Order #PO-48213 - Northwind Retail Group

Hi Comena Team,

Please find our purchase order details below for processing.

PO Number: PO-48213
Order Date: July 14, 2026
Ship To: Northwind Retail Group, 4400 Distribution Way, Suite 220, Columbus, OH 43215
Currency: USD

Line Items:
1. SKU: CMX-1001 - Industrial Shelving Unit, 72in - Qty: 40 - Unit: EA - Requested Delivery: 2026-08-01
2. SKU: CMX-2050 - Heavy Duty Pallet Wrap, 20in x 1000ft - Qty: 120 - Unit: CS - Requested Delivery: 2026-08-01
3. SKU: CMX-3110 - Warehouse Safety Cones (Pack of 6) - Qty: 15 - Unit: PK - Requested Delivery: 2026-08-05

Customer Reference for all lines: NWR-Q3-Restock

Please confirm receipt and expected ship date.

Best regards,
Dana Whitfield
Procurement Manager, Northwind Retail Group
dana.whitfield@northwindretail.com | (614) 555-0148`,
  },
  {
    id: "german-kw",
    label: "German (Bestellung, KW 32)",
    description: "ISO week delivery date, umlauts",
    body: `Betreff: Bestellung Nr. BE-77291 - Müller Baustoffe GmbH

Sehr geehrtes Comena-Team,

anbei unsere Bestellung für die kommende Lieferung.

Bestellnummer: BE-77291
Bestelldatum: 15.07.2026
Lieferadresse: Müller Baustoffe GmbH, Königsallee 88, 40212 Düsseldorf
Währung: EUR

Positionen:
1. Artikel-Nr.: MB-5510 - Zementsäcke, 25kg - Menge: 200 - Einheit: Sack - Liefertermin: KW 32
2. Artikel-Nr.: MB-6620 - Bewehrungsstahl, 12mm, 6m Länge - Menge: 80 - Einheit: Stange - Liefertermin: KW 32
3. Artikel-Nr.: MB-7040 - Schutzhelme, weiß - Menge: 25 - Einheit: Stück - Liefertermin: KW 33

Kundenreferenz: MB-Projekt-Nordbrücke

Bitte bestätigen Sie den Eingang dieser Bestellung.

Mit freundlichen Grüßen
Katrin Straßburger
Einkaufsleiterin, Müller Baustoffe GmbH
katrin.strassburger@muellerbaustoffe.de | +49 211 555 0192`,
  },
  {
    id: "no-sku",
    label: "English, no SKUs",
    description: "Only product descriptions - no product codes",
    body: `Subject: Order Request - Riverside Cafe Supplies

Hello,

We'd like to place an order for the following items. We don't have your SKU catalog handy, so please match these to your current product codes.

Order Date: July 16, 2026
Ship To: Riverside Cafe, 12 Harbor Street, Portland, ME 04101
Currency: USD

Items needed:
- 50 units of the 12oz insulated paper coffee cups (recyclable line)
- 10 cases of the medium roast whole bean coffee, 5lb bags
- 30 units of the wooden stir sticks, 200-count boxes

No PO number yet - please invoice directly to our AP department, reference "Riverside-July".

Requested delivery: as soon as available, ideally within 2 weeks.

Thanks so much,
Marcus Ibe
Owner, Riverside Cafe
marcus@riversidecafe.example`,
  },
  {
    id: "ambiguous-qty",
    label: "Ambiguous quantities",
    description: '"a couple of boxes", relative delivery date',
    body: `Subject: Re: Restock order

Hey team,

Following up on our call - go ahead and send over the restock. I think we need a couple of boxes of the small gift bags, and also 2 pallets of the printer paper we always get (the standard letter size, 20lb).

PO: PO-90144
Ship to our usual warehouse address (Meridian Fulfillment, 800 Commerce Dr, Reno, NV 89502).
Currency: USD

Can you get this to us by end of next week? That would be perfect timing before our promo starts.

Let me know if you need anything else from us.

Cheers,
Priya Anand
Operations, Meridian Fulfillment`,
  },
  {
    id: "mixed-chatty",
    label: "Multi-item mix + chatty signature",
    description: "Mixed SKU/no-SKU, relative date, greeting to ignore",
    body: `Subject: Bestellung / Order - Combined shipment

Hi Comena team,

Hope you're doing well! It's been a busy quarter here, hope things are going smoothly on your end too :)

A few things we need for next month - some with our usual SKUs, a couple of new items I don't have codes for yet:

1. SKU: CMX-4410 - Corrugated Shipping Boxes, 18x18x18 - Qty: 60 - Unit: EA
2. The new eco-friendly bubble mailers we talked about last month, size #4 - need about 500 of them
3. SKU: CMX-5120 - Packing Tape, Clear, 2in x 110yd (Case of 36) - Qty: 8 - Unit: CS
4. Some of the anti-static foam sheets, whatever size you'd recommend for shipping electronics - maybe 3 pallets worth

PO Number: PO-60833
Order Date: 17 July 2026
Ship To: Comena Fulfillment Center, 2200 Logistics Pkwy, Building C, Memphis, TN 38118
Currency: USD

Also - could you have this ready by next Friday? We've got a big shipment going out and want to be stocked up in time.

Thanks a ton, appreciate you guys as always!

Best,
Jordan Kessler
Supply Chain Coordinator
Comena Fulfillment Center
(901) 555-0173 | jordan.kessler@comenafulfillment.example

P.S. - if pricing changed on any of these since last quarter, just flag it for us, no need to hold up the order.`,
  },
];
