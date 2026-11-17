import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    custom_fields = {
        "Company": [
            {
                "fieldname": "custom_lineage",
                "label": "Lineage",
                "fieldtype": "Data",
                "insert_after": "company_name",
            },
            {
                "fieldname": "company_description",
                "label": "Description (Donation Page)",
                "fieldtype": "Small Text",
                "insert_after": "custom_lineage",
            },
            {
                "fieldname": "custom_show_on_donation_page",
                "label": "Show On Donation Page",
                "fieldtype": "Check",
                "insert_after": "company_description",
                "default": "0",
            },
            {
                "fieldname": "custom_razorpay_section",
                "label": "Razorpay (Donation Gateway)",
                "fieldtype": "Section Break",
                "insert_after": "custom_show_on_donation_page",
                "collapsible": 1,
            },
            {
                "fieldname": "custom_razorpay_key_id",
                "label": "Razorpay Key ID",
                "fieldtype": "Data",
                "insert_after": "custom_razorpay_section",
            },
            {
                "fieldname": "custom_razorpay_key_secret",
                "label": "Razorpay Key Secret",
                "fieldtype": "Password",
                "insert_after": "custom_razorpay_key_id",
            },
            {
                "fieldname": "custom_razorpay_webhook_secret",
                "label": "Razorpay Webhook Secret",
                "fieldtype": "Password",
                "insert_after": "custom_razorpay_key_secret",
            },
            {
                "fieldname": "custom_print_format",
                "label": "Donation Receipt Print Format",
                "fieldtype": "Link",
                "options": "Print Format",
                "insert_after": "custom_razorpay_webhook_secret",
            },
            {
                "fieldname": "custom_wa_section",
                "label": "WhatsApp Receipt (Meta Cloud API)",
                "fieldtype": "Section Break",
                "insert_after": "custom_print_format",
                "collapsible": 1,
            },
            {
                "fieldname": "custom_wa_enabled",
                "label": "Send Receipt On WhatsApp",
                "fieldtype": "Check",
                "insert_after": "custom_wa_section",
                "default": "0",
            },
            {
                "fieldname": "custom_wa_phone_number_id",
                "label": "WhatsApp Phone Number ID",
                "fieldtype": "Data",
                "insert_after": "custom_wa_enabled",
                "description": "Meta > WhatsApp > API setup > Phone number ID (not the phone number itself)",
            },
            {
                "fieldname": "custom_wa_access_token",
                "label": "WhatsApp Access Token (permanent)",
                "fieldtype": "Password",
                "insert_after": "custom_wa_phone_number_id",
                "description": "System User token with whatsapp_business_messaging + whatsapp_business_management",
            },
            {
                "fieldname": "custom_wa_app_secret",
                "label": "WhatsApp App Secret",
                "fieldtype": "Password",
                "insert_after": "custom_wa_access_token",
                "description": "Meta App > App settings > Basic > App secret (used to verify webhook signature)",
            },
            {
                "fieldname": "custom_wa_verify_token",
                "label": "WhatsApp Verify Token",
                "fieldtype": "Password",
                "insert_after": "custom_wa_app_secret",
                "description": "Any secret text you invent; type the same text in Meta > Webhooks > Verify token",
            },
            {
                "fieldname": "custom_wa_template_name",
                "label": "WhatsApp Template Name",
                "fieldtype": "Data",
                "insert_after": "custom_wa_verify_token",
                "default": "donation_receipt",
            },
            {
                "fieldname": "custom_wa_template_lang",
                "label": "WhatsApp Template Language Code",
                "fieldtype": "Data",
                "insert_after": "custom_wa_template_name",
                "default": "en",
            },
        ],

        "Customer": [
            {
                "fieldname": "custom_aadhaar",
                "label": "Aadhaar Number",
                "fieldtype": "Data",
                "insert_after": "pan",
                "length": 12,
            },
        ],

        "Sales Invoice": [
            {
                "fieldname": "custom_donor_mobile",
                "label": "Donor Mobile",
                "fieldtype": "Data",
                "insert_after": "customer",
            },
            {
                "fieldname": "custom_donor_pan",
                "label": "Donor PAN",
                "fieldtype": "Data",
                "insert_after": "custom_donor_mobile",
            },
            {
                "fieldname": "custom_donor_aadhaar",
                "label": "Donor Aadhaar",
                "fieldtype": "Data",
                "insert_after": "custom_donor_pan",
            },
            {
                "fieldname": "custom_donation_purpose",
                "label": "Donation Purpose",
                "fieldtype": "Link",
                "options": "Donation Type",
                "insert_after": "custom_donor_aadhaar",
            },
            {
                "fieldname": "custom_easebuzz_txnid",
                "label": "Easebuzz Txn ID",
                "fieldtype": "Data",
                "insert_after": "custom_donation_purpose",
            },
            {
                "fieldname": "custom_razorpay_order_id",
                "label": "Razorpay Order ID",
                "fieldtype": "Data",
                "insert_after": "custom_easebuzz_txnid",
            },
            {
                "fieldname": "custom_in_kind_details",
                "label": "In-Kind Donation Details",
                "fieldtype": "Small Text",
                "insert_after": "custom_razorpay_order_id",
            },
            {
                "fieldname": "custom_wa_opt_in",
                "label": "Donor Opted In For WhatsApp",
                "fieldtype": "Check",
                "insert_after": "custom_in_kind_details",
                "read_only": 1,
            },
            {
                "fieldname": "custom_wa_status",
                "label": "WhatsApp Status",
                "fieldtype": "Data",
                "insert_after": "custom_wa_opt_in",
                "read_only": 1,
                "in_standard_filter": 1,
            },
            {
                "fieldname": "custom_wa_error",
                "label": "WhatsApp Error",
                "fieldtype": "Data",
                "insert_after": "custom_wa_status",
                "read_only": 1,
            },
            {
                "fieldname": "custom_wa_message_id",
                "label": "WhatsApp Message ID",
                "fieldtype": "Data",
                "insert_after": "custom_wa_error",
                "read_only": 1,
            },
        ],

        "Payment Entry": [
            {
                "fieldname": "custom_bank_name",
                "label": "Bank Name (Cheque)",
                "fieldtype": "Data",
                "insert_after": "reference_date",
            },
            {
                # Who/what created this entry: "Webhook", "Browser callback", "Staff counter".
                # Blank = created by hand (or before this field existed).
                "fieldname": "custom_recorded_via",
                "label": "Recorded Via",
                "fieldtype": "Data",
                "insert_after": "custom_bank_name",
                "read_only": 1,
                "in_list_view": 1,
                "in_standard_filter": 1,
            },
        ],
    }

    for doctype, fields in custom_fields.items():

        for field in fields:
            fieldname = field["fieldname"]

            # Check whether field already exists as a Custom Field
            if frappe.db.exists(
                "Custom Field",
                {
                    "dt": doctype,
                    "fieldname": fieldname,
                },
            ):
                print(
                    f"SKIPPED: {doctype}.{fieldname} already exists"
                )
                continue

            # Also check standard DocType fields (in case it's a core field)
            meta = frappe.get_meta(doctype)

            if meta.has_field(fieldname):
                print(
                    f"SKIPPED: {doctype}.{fieldname} already exists in DocType"
                )
                continue

            try:
                create_custom_fields(
                    {
                        doctype: [field]
                    },
                    update=True,
                )

                print(
                    f"CREATED: {doctype}.{fieldname}"
                )

            except Exception as e:
                # Never stop migration because of one field
                print(
                    f"SKIPPED/ERROR: {doctype}.{fieldname} -> {str(e)}"
                )
                frappe.db.rollback()

    frappe.db.commit()

    print(
        "Donation custom fields migration completed successfully."
    )
