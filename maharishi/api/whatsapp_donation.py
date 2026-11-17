# -----------------------------------------------------------------------
# whatsapp_donation.py      ->  apps/maharishi/maharishi/api/whatsapp_donation.py
#
# Donor ko receipt PDF WhatsApp (Meta Cloud API) par bhejna + delivery status webhook.
#
# Flow (har trust ka apna WhatsApp number / token Company form me):
#   payment record hoti hai (Razorpay ya counter)  ->  queue_receipt(si)
#   background job send_receipt():  PDF banao -> Meta ko upload (media id)
#                                   -> approved template "donation_receipt" bhejo
#   Meta webhook (whatsapp_webhook) -> sent / delivered / read / failed Sales Invoice par
#
# Rules:
#   * Donation kabhi block nahi hoti - WhatsApp fail ho to sirf Error Log + status.
#   * Sirf wahi donor jisne form me opt-in tick kiya (Sales Invoice.custom_wa_opt_in).
#   * Template body variables: {{1}} donor name, {{2}} amount, {{3}} trust, {{4}} receipt no.
#   * Header = Document (PDF). Media har message ke saath upload hota hai.
# -----------------------------------------------------------------------

import hashlib
import hmac
import json
import re

import requests
import frappe
from frappe import _

GRAPH_VERSION_DEFAULT = "v23.0"       # override: bench set-config whatsapp_graph_version v24.0
TIMEOUT = 30

# status order - webhook events can arrive out of order, never go backwards
_RANK = {"Queued": 0, "Accepted": 1, "Sent": 2, "Delivered": 3, "Read": 4}


# ------------------------------------------------------------------ config
def _graph(path):
    version = frappe.conf.get("whatsapp_graph_version") or GRAPH_VERSION_DEFAULT
    return "https://graph.facebook.com/{0}/{1}".format(version, path.lstrip("/"))


def _secret(company, fieldname):
    from frappe.utils.password import get_decrypted_password

    return get_decrypted_password("Company", company, fieldname, raise_exception=False)


def get_wa_config(company):
    """Company ka WhatsApp config, ya None agar band / adhura ho."""
    if not frappe.db.get_value("Company", company, "custom_wa_enabled"):
        return None
    phone_number_id = (frappe.db.get_value("Company", company, "custom_wa_phone_number_id") or "").strip()
    token = _secret(company, "custom_wa_access_token")
    if not phone_number_id or not token:
        return None
    return frappe._dict(
        phone_number_id=phone_number_id,
        token=token.strip(),
        template=(frappe.db.get_value("Company", company, "custom_wa_template_name") or "donation_receipt").strip(),
        lang=(frappe.db.get_value("Company", company, "custom_wa_template_lang") or "en").strip(),
    )


def _to_wa_number(mobile):
    """10 digit Indian mobile -> 91XXXXXXXXXX (Meta ko + ke bina, country code ke saath)."""
    digits = re.sub(r"\D", "", mobile or "")
    if len(digits) == 12 and digits.startswith("91"):
        return digits
    if len(digits) == 10:
        return "91" + digits
    return None


# ------------------------------------------------------------------ status helpers
def _set_status(si_name, status, error=None, message_id=None):
    values = {"custom_wa_status": status, "custom_wa_error": (error or "")[:140]}
    if message_id:
        values["custom_wa_message_id"] = message_id
    frappe.db.set_value("Sales Invoice", si_name, values, update_modified=False)


# ------------------------------------------------------------------ queue + send
def queue_receipt(si_name):
    """Payment record hone ke baad bulao. Kabhi exception nahi uthata."""
    try:
        si = frappe.db.get_value(
            "Sales Invoice", si_name,
            ["company", "custom_wa_opt_in", "custom_donor_mobile", "custom_wa_status"], as_dict=True,
        )
        if not si or not si.custom_wa_opt_in:
            return False
        if si.custom_wa_status:                     # already queued / sent - double call (webhook + browser)
            return False
        if not get_wa_config(si.company):
            _set_status(si_name, "Skipped", "WhatsApp not configured for this trust")
            return False
        if not _to_wa_number(si.custom_donor_mobile):
            _set_status(si_name, "Skipped", "Invalid mobile number")
            return False

        _set_status(si_name, "Queued")
        frappe.enqueue(
            "maharishi.api.whatsapp_donation.send_receipt",
            queue="short", timeout=180,
            enqueue_after_commit=True, si_name=si_name,
        )
        return True
    except Exception:
        frappe.log_error(frappe.get_traceback(), "WhatsApp: could not queue receipt " + str(si_name))
        return False


def send_receipt(si_name, **_ignored):
    """Background job (extra kwargs ignored so jobs queued by an older version still run). PDF -> upload -> template message. Failure = log + status, no raise."""
    try:
        si = frappe.get_doc("Sales Invoice", si_name)
        cfg = get_wa_config(si.company)
        to = _to_wa_number(si.get("custom_donor_mobile"))
        if not cfg or not to:
            _set_status(si_name, "Skipped", "Not configured / invalid mobile")
            return

        pdf = _receipt_pdf(si)
        media_id = _upload_pdf(cfg, si.name, pdf)
        message_id = _send_template(cfg, to, si, media_id)
        _set_status(si_name, "Accepted", message_id=message_id)
        frappe.db.commit()
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "WhatsApp: send failed " + str(si_name))
        try:
            _set_status(si_name, "Failed", str(e))
            frappe.db.commit()
        except Exception:
            pass


def _receipt_pdf(si):
    from maharishi.api.donation import _drop_blank_pages

    print_format = frappe.db.get_value("Company", si.company, "custom_print_format") or "Standard"
    return _drop_blank_pages(
        frappe.get_print("Sales Invoice", si.name, print_format=print_format, as_pdf=True)
    )


def _api_error(resp):
    try:
        err = (resp.json() or {}).get("error") or {}
        return "{0} {1}".format(err.get("code", resp.status_code), err.get("error_data", {}).get("details") or err.get("message", ""))
    except Exception:
        return "HTTP {0}".format(resp.status_code)


def _upload_pdf(cfg, si_name, pdf):
    resp = requests.post(
        _graph("{0}/media".format(cfg.phone_number_id)),
        headers={"Authorization": "Bearer " + cfg.token},
        data={"messaging_product": "whatsapp", "type": "application/pdf"},
        files={"file": (si_name + ".pdf", pdf, "application/pdf")},
        timeout=TIMEOUT,
    )
    if resp.status_code != 200 or not resp.json().get("id"):
        frappe.throw("Media upload failed: " + _api_error(resp))
    return resp.json()["id"]


def _send_template(cfg, to, si, media_id):
    def text(v):
        # template parameter: no newlines/tabs, <= 1024 chars
        return re.sub(r"\s+", " ", str(v or "")).strip()[:200] or "-"

    body = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "template",
        "template": {
            "name": cfg.template,
            "language": {"code": cfg.lang},
            "components": [
                {"type": "header", "parameters": [
                    {"type": "document", "document": {"id": media_id, "filename": si.name + ".pdf"}}
                ]},
                {"type": "body", "parameters": [
                    {"type": "text", "text": text(si.customer_name)},
                    {"type": "text", "text": text("{0:,.2f}".format(float(si.grand_total or 0)))},
                    {"type": "text", "text": text(si.company)},
                    {"type": "text", "text": text(si.name)},
                ]},
            ],
        },
    }
    resp = requests.post(
        _graph("{0}/messages".format(cfg.phone_number_id)),
        headers={"Authorization": "Bearer " + cfg.token},
        json=body, timeout=TIMEOUT,
    )
    if resp.status_code != 200:
        frappe.throw("Message rejected: " + _api_error(resp))
    msgs = resp.json().get("messages") or []
    if not msgs or not msgs[0].get("id"):
        frappe.throw("Message rejected: no message id returned")
    return msgs[0]["id"]


@frappe.whitelist()
def resend_receipt(sales_invoice):
    """Staff: status Failed/Skipped ho to dobara bhejo (Client Script button ya console se)."""
    from maharishi.api.donation import _is_staff

    if not _is_staff():
        frappe.throw(_("Not permitted"), frappe.PermissionError)
    if not frappe.db.get_value("Sales Invoice", sales_invoice, "custom_wa_opt_in"):
        frappe.throw(_("Donor did not opt in for WhatsApp"))
    frappe.db.set_value("Sales Invoice", sales_invoice, {"custom_wa_status": "", "custom_wa_error": ""}, update_modified=False)
    return {"queued": queue_receipt(sales_invoice)}


# ------------------------------------------------------------------ webhook
# Meta dashboard -> WhatsApp -> Configuration:
#   Callback URL : https://<site>/api/method/maharishi.api.whatsapp_donation.whatsapp_webhook
#   Verify token : Company form "WhatsApp Verify Token" me jo likha hai wahi
#   Subscribe    : messages
@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
def whatsapp_webhook():
    if frappe.request.method == "GET":
        return _verify_handshake()
    return _receive_events()


def _plain(text, status=200):
    from werkzeug.wrappers import Response

    return Response(text, status=status, mimetype="text/plain")


def _verify_handshake():
    args = frappe.request.args
    mode = args.get("hub.mode")
    token = args.get("hub.verify_token") or ""
    challenge = args.get("hub.challenge") or ""

    if mode == "subscribe" and token and challenge:
        for company in frappe.get_all("Company", filters={"custom_wa_enabled": 1}, pluck="name"):
            stored = _secret(company, "custom_wa_verify_token") or ""
            if stored and hmac.compare_digest(stored.encode("utf-8"), token.encode("utf-8")):
                return _plain(challenge)
    return _plain("Forbidden", 403)


def _receive_events():
    raw = frappe.request.get_data()
    signature = frappe.get_request_header("X-Hub-Signature-256") or ""

    try:
        payload = json.loads(raw)
    except Exception:
        return _plain("bad payload", 400)

    # which trust? (each trust = own Meta app = own app secret) -> via phone_number_id
    phone_ids = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            pid = ((change.get("value") or {}).get("metadata") or {}).get("phone_number_id")
            if pid and pid not in phone_ids:
                phone_ids.append(pid)

    company = None
    for pid in phone_ids:
        company = frappe.db.get_value("Company", {"custom_wa_phone_number_id": pid}, "name")
        if company:
            break
    if not company:
        return _plain("ok")                       # not ours - ack so Meta does not retry

    secret = _secret(company, "custom_wa_app_secret")
    if not secret:
        frappe.log_error("whatsapp app secret not set for " + company, "WhatsApp webhook")
        return _plain("secret missing", 400)

    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        frappe.log_error("Invalid WhatsApp webhook signature for " + company, "WhatsApp webhook")
        return _plain("invalid signature", 403)

    try:
        _apply_statuses(payload)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "WhatsApp webhook processing failed")
    return _plain("ok")


def _apply_statuses(payload):
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            for st in (change.get("value") or {}).get("statuses") or []:
                wamid = st.get("id")
                new = {"sent": "Sent", "delivered": "Delivered", "read": "Read", "failed": "Failed"}.get(st.get("status"))
                if not wamid or not new:
                    continue
                si_name = frappe.db.get_value("Sales Invoice", {"custom_wa_message_id": wamid}, "name")
                if not si_name:
                    continue
                current = frappe.db.get_value("Sales Invoice", si_name, "custom_wa_status") or ""

                if new == "Failed":
                    errs = st.get("errors") or [{}]
                    e = errs[0]
                    detail = "{0} {1}".format(e.get("code", ""), (e.get("error_data") or {}).get("details") or e.get("title") or e.get("message") or "").strip()
                    _set_status(si_name, "Failed", detail)
                elif current != "Failed" and _RANK.get(new, 0) > _RANK.get(current, -1):
                    _set_status(si_name, new)
                elif current == "Failed" and new in ("Delivered", "Read"):
                    _set_status(si_name, new)       # late success after an early failed
