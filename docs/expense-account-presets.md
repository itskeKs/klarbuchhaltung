# Expense account presets

In **Zahlungen**, open an outgoing payment and choose **Betriebsausgabe**. Selecting
an SKR03 account suggests a rate. The same suggestions appear in **Dokumente** and
on each split position. Standard presets suggest 19%, except **4940 - Fachliteratur**
at 7%. Small-business profiles and custom accounts outside the standard catalog
suggest zero. A receipt rule with a recorded zero keeps that choice for the same vendor
and account.

Check the rate against the supporting document and change it if needed. Switching
accounts refreshes the suggestion. Selecting the same account again keeps your choice.
If a rule's account is unavailable, choose an available account before booking. Each
populated position needs an account and a rate. Reopen a booking to see its stored
account and tax treatment. **Kategorien** lists the presets and the active profile's
additional accounts.

Use **4530 - Laufende Kfz-Betriebskosten** for fuel used by a vehicle held as a business asset and **4595 - Fremdfahrzeugkosten (Mietwagen)** for short-term vehicle hire. The examples with deductible VAT assume wholly business use and eligibility for the full German input VAT deduction. For a €119 domestic fuel purchase used exclusively for sales exempt under the small-business scheme (§ 19 UStG), select **ohne USt.** to record an expense of €119 and €0 of German input VAT. See the [Federal Ministry of Finance guidance on § 19, section 15.13(6)](https://www.bundesfinanzministerium.de/Content/DE/Downloads/BMF_Schreiben/Steuerarten/Umsatzsteuer/Umsatzsteuer-Anwendungserlass/2025-03-18-sonderregelung-kleinunternehmer.pdf?__blob=publicationFile&v=2).

For a €60 fuel receipt or €120 rental receipt showing Austrian VAT, deliberately choose zero German input VAT. A €119 fuel receipt showing 19% German VAT yields €100 net and €19 input VAT when you select 19%.

## Reference inventory

The table covers all 91 choices reported in [the SumUp inventory](https://github.com/itskeKs/klarbuchhaltung/issues/22). German names identify the reference choices. Numbers identify selectable presets, checked against [DATEV SKR03, January 2026, article 11174](https://www.datev.de/web/de/shop/produkt-details/kontenrahmen-datev-skr-03-11174). A condition limits a mapping to the transaction described. An open case needs more information or a different booking mechanism.

| Group | Reference choice | Preset or open case |
| --- | --- | --- |
| Advertising | Werbekosten / Repräsentationskosten / Bewirtung | 4600 for advertising and 4640 only for deductible representation costs. Non-deductible representation (4655) remains open. Client entertainment (4650) is open. The ordinary expense entry recognizes the full net amount and cannot distinguish deductible and non-deductible portions while retaining the correct input VAT. |
| Advertising | Reisekosten (Mitarbeiter) / Reisekosten (Inhaber) | Use 4660 for domestic employee travel invoiced to the business with German VAT. Select the German VAT rate shown on that invoice. Foreign VAT, per diems and reimbursements are open cases. Proprietor travel is also open. EÜR requires separate reporting for transport and accommodation, so the shared picker omits aggregate account 4670. See footnote 18 in the [DATEV SKR03 chart](https://www.datev.de/content/dam/markenassets/themen-und-produktgruppen/zielgruppen/mandant/unternehmer/branche/bau/11174%20SKR03%20BilrUg.pdf). |
| Sales | Geschenke und Streuartikel | Open. Gifts and low-value promotional items have different deductibility and posting rules. |
| Sales | Verkaufsprovisionen / Versand, Transport und Logistik / Verpackung | 4760 / 4730 (outbound freight) / 4710 respectively. |
| Sales | Transportversicherung | Open for transport insurance (4750). |
| Business services | Beratungsservice | 4950 for professional advice. |
| Business services | Forschungsdienste / Kreative Dienste / Sonstige Geschäftsdienste | 3100 for subcontracted work used to deliver the business's own goods or services. Open for other uses. For example, design for an advertisement belongs under 4600. |
| Office | Bürobedarf / Porto / Telefon und Kommunikation / Internet | 4930 for supplies, 4920 for telephone and 4925 for internet. Postage (4910) remains open. |
| Office | Büroausstattung / Hardware (über EUR 1000) | Open for asset purchases, including low-value assets (0480). The ordinary expense path recognizes the purchase immediately. It cannot establish asset eligibility, the depreciation basis or the write-off schedule. |
| Office | Bücher und Zeitschriften / Aus- und Fortbildung / Kleingeräte | 4940 for professional literature, 4945 for training, 4985 only for directly deductible tools and small devices. Durable tools requiring capitalization remain open. Choose the rate on the receipt, including 7% for a qualifying publication or zero for exempt training. |
| Office | Software / Sonstige allgem. Kosten | 4980 for a running software subscription, 4900 for other operating expenses. Acquired intangible assets are a separate case. |
| Premises | Miete / Heizung und Klimatisierung | 4210 only for business premises rent with German VAT explicitly shown on the lease or invoice. Exempt leases remain open. Use 4230 for running heating costs. An installed air conditioning system needs an asset assessment. |
| Premises | Gas / Strom / Wasser | All three utilities use 4240. Select the rate shown on the invoice. A €107 water bill showing 7% VAT contributes €100 net expense and €7 input VAT. |
| Premises | Abfallgebühren / Reinigung / Instandhaltung | 4969 applies to commercial waste collection invoiced with VAT. Municipal waste charges without VAT remain open. Use 4250 for cleaning and 4260 for maintenance of business premises. |
| Vehicles | Kfz-Betriebskosten / Mietwagen | 4530 for a vehicle held as a business asset. Use 4595 for short-term business vehicle hire. Business trips in a privately held vehicle remain open. DATEV identifies their costs separately under 4590, and this picker does not calculate a mileage allowance or business-use share. See the [DATEV SKR03 chart, p. 23](https://www.datev.de/content/dam/markenassets/themen-und-produktgruppen/zielgruppen/mandant/unternehmer/branche/bau/11174%20SKR03%20BilrUg.pdf#page=23). |
| Vehicles | Kfz-Versicherung / Kfz-Steuern | Open for accounts 4520 and 4510. |
| Vehicles | PKW-Kauf / Kauf anderer Fahrzeuge | Open. A vehicle purchase requires an asset record and depreciation. |
| Vehicles | Verwendung von Gegenst.19% USt. (Firmenwagen) / Fahrtkosten Wohnung-Arbeit (Firmenwagen) | Open. Private use and commuting adjustments require benefit valuation and separate tax treatment. |
| Tangible assets | Grundbesitz / Gebäude / Technische Anlagen / Maschinen | Open. Land, buildings, equipment and machinery need asset accounting, including a distinction between depreciable assets and land. |
| Tangible assets | Kautionen | Open. A refundable deposit on 1525 is neutral in the EÜR. [Deposit VAT follow-up](https://github.com/itskeKs/klarbuchhaltung/issues/23). |
| Intangibles and investments | Kapitalanlagen / Patente und Rechte | Open. Investments and acquired rights need capital treatment. |
| Materials | Waren / Rohstoffe / Fremdleistung | 3200 for goods purchased for resale, 3000 for purchased materials, 3100 for subcontracted work. Choose the applicable VAT treatment separately. |
| Insurance and fees | Versicherung / Beiträge / Lizenzgebühren | Insurance (4360) and membership dues (4380) remain open. Use 4964 for time-limited rights of use with the tax treatment from the receipt. |
| Professional fees | Rechtskosten / Abschluss- und Prüfungskosten / Buchführungskosten | 4950 / 4957 / 4955 respectively. |
| Finance | Kosten des Geldverkehrs | Open for exempt fees on 4970. The separate Bankgebühr action omits the expense from EÜR. [Bank fee follow-up](https://github.com/itskeKs/klarbuchhaltung/issues/25). |
| Finance | Zinsen und ähnliche Ausgaben | Open. The ledger treats 1000–2999 as neutral for EÜR, which would suppress expense recognition for a 21xx interest account. |
| Finance | Finanzielle Berichtigungen / Uneinbringliche Forderungen / Skonto | Open. Adjustments, write-offs and discounts require the original transaction and its VAT treatment. |
| Finance | Einlage Inhaber / Entnahme Inhaber | Open as expense presets. Capital movements need their direction and private classification. |
| Finance | Spenden | Open. Recipient, legal form and deductibility determine treatment. |
| Payroll | Gehälter Arbeitnehmer / Aushilfslöhne / Löhne Arbeitnehmer | Open. A net salary transfer does not establish gross payroll expense. |
| Payroll | Lohn und Kirchensteuer Gehälter / Lohn und Kirchensteuer Aushilfslöhne / Lohn und Kirchensteuer Löhne / Pauschale Steuer sonstiges | Open. Remittances need the payroll liability or employer tax to which they relate. |
| Payroll | Sozialver. Arbeitnehmers Gehälter / Sozialvers. Arbeitnehmers Löhne / Sozialvers. Arbeitnehmers Aushilfslöhne / Sozialvers. Arbeitgebers | Open. Employee withholding and employer contributions need a payroll breakdown. |
| Payroll | Erstattungen Sozialvers. / Krankheitskosten und Krankengeld / Arbeitslosenkosten | Open. Reimbursements, benefits and contributions require the underlying payroll event and payment direction. |
| Payroll | KM-Gelderstattung / Berufsgenossenschaft | Open. A dedicated 4668 mileage or 4138 occupational insurance preset needs a tax treatment suitable for reimbursements and contributions without deductible VAT. |
| Payroll | Verrechnete Sachbezüge Arbeitnehmer / Fahrtkosten Wohn./Arbeitsstätte | Open. Noncash benefits and commuting allowances require payroll valuation. |
| Payroll | Freiw. soziale Aufw. LSt-pfl. / Freiw. soziale Aufw. LSt-frei | Open. The payroll record determines taxability and whether the benefit has already been expensed. |
| Taxes | Einkommensteuer / Unternehmenssteuer / Unternehmenssteuer (kommunal) | Open. Legal form, type of tax and deductibility determine whether the payment belongs to the proprietor or the business. |
| Taxes | USt.-Zahlung / Einfuhrumsatzsteuer | Open as presets. Settlement of a VAT return must reconcile the liability. Import VAT already has a dedicated tax treatment which populates the import VAT field. |
| Taxes | Arbeitgeberbeiträge Sozialversicherung | Open. As with the payroll choice, the transfer must be reconciled with the employer portion of the payroll record. |

## Reading earlier bookings

Earlier bookings retain their saved account text. Older presets used 4250 for office rent and 4909 for bank charges. For new standard bookings, use 4210 for business premises rent invoiced with German VAT and 4250 for cleaning. The table explains the open bank fee case. Deliberately configured account lists remain profile-specific.
