# Copyright (c) 2026, RRS and contributors
# For license information, please see license.txt

from datetime import date

import frappe
from frappe import _
from frappe.utils import formatdate, getdate

from monthly_lock.monthly_lock.doctype.monthly_lock_settings.monthly_lock_settings import (
	CACHE_KEY,
	MONTH_MAP,
)

SKIP_MODULES = frozenset(
	{
		"Core",
		"Custom",
		"Desk",
		"Email",
		"Website",
		"Workflow",
		"Printing",
		"Integrations",
		"Automation",
		"Geo",
		"Contacts",
		"Monthly Lock",
	}
)

DATE_FIELD_CANDIDATES = (
	"posting_date",
	"transaction_date",
	"bill_date",
	"reference_date",
	"schedule_date",
	"from_date",
	"start_date",
	"cheque_date",
)

PARTY_TYPE_FIELDS = ("party_type", "quotation_to")
PARTY_VALUES = frozenset({"Customer", "Supplier"})


class MonthlyLockError(frappe.ValidationError):
	pass


def get_lock_config():
	"""Return cached Monthly Lock Settings config: enabled + list of locked period dicts."""
	cached = frappe.cache.get_value(CACHE_KEY)
	if cached is not None:
		return cached

	if not frappe.db.table_exists("Monthly Lock Period") or not frappe.db.exists("DocType", "Monthly Lock Settings"):
		return {"enabled": False, "locked_periods": []}

	settings = frappe.get_cached_doc("Monthly Lock Settings")
	locked_periods = []
	for row in settings.periods or []:
		if row.status == "Locked" and row.from_date and row.to_date:
			locked_periods.append(
				{
					"year": int(row.year),
					"month": row.month,
					"month_num": MONTH_MAP.get(row.month),
					"from_date": str(row.from_date),
					"to_date": str(row.to_date),
				}
			)

	config = {
		"enabled": bool(settings.enabled),
		"locked_periods": locked_periods,
	}
	frappe.cache.set_value(CACHE_KEY, config)
	return config


def _get_doctype_inspection(doctype):
	"""Inspect DocType metadata once to find date fields and Customer/Supplier link fields."""
	local_cache = getattr(frappe.local, "monthly_lock_dt_cache", None)
	if local_cache is None:
		local_cache = {}
		frappe.local.monthly_lock_dt_cache = local_cache

	if doctype in local_cache:
		return local_cache[doctype]

	meta = frappe.get_meta(doctype)
	if meta.issingle or meta.istable or meta.module in SKIP_MODULES:
		local_cache[doctype] = None
		return None

	date_fields = [f for f in DATE_FIELD_CANDIDATES if meta.has_field(f)]
	if not date_fields:
		local_cache[doctype] = None
		return None

	direct_party_links = [
		df.fieldname
		for df in meta.fields
		if df.fieldtype == "Link" and df.options in PARTY_VALUES
	]
	direct_party_types = [f for f in PARTY_TYPE_FIELDS if meta.has_field(f)]

	child_tables = []
	for df in meta.get_table_fields():
		child_meta = frappe.get_meta(df.options)
		child_links = [
			cdf.fieldname
			for cdf in child_meta.fields
			if cdf.fieldtype == "Link" and cdf.options in PARTY_VALUES
		]
		child_party_types = [f for f in PARTY_TYPE_FIELDS if child_meta.has_field(f)]
		if child_links or child_party_types:
			child_tables.append(
				{
					"fieldname": df.fieldname,
					"links": child_links,
					"party_types": child_party_types,
				}
			)

	if not (direct_party_links or direct_party_types or child_tables):
		local_cache[doctype] = None
		return None

	info = {
		"date_field": date_fields[0],
		"direct_links": direct_party_links,
		"direct_party_types": direct_party_types,
		"child_tables": child_tables,
	}
	local_cache[doctype] = info
	return info


def _doc_involves_customer_or_supplier(doc, info):
	"""Return True if the document has a Customer or Supplier reference."""
	for fieldname in info["direct_links"]:
		if doc.get(fieldname):
			return True

	for pt_field in info["direct_party_types"]:
		if doc.get(pt_field) in PARTY_VALUES:
			return True

	for child_info in info["child_tables"]:
		for row in doc.get(child_info["fieldname"]) or []:
			for fieldname in child_info["links"]:
				if row.get(fieldname):
					return True
			for pt_field in child_info["party_types"]:
				if row.get(pt_field) in PARTY_VALUES:
					return True

	return False


def _find_locked_period(target_date, locked_periods):
	if not target_date:
		return None
	d = getdate(target_date)
	for period in locked_periods:
		if getdate(period["from_date"]) <= d <= getdate(period["to_date"]):
			return period
	return None


def validate_monthly_lock(doc, method=None):
	"""Block create/edit/submit/cancel/amend/delete for Customer/Supplier docs in a locked month."""
	if (
		frappe.flags.in_install
		or frappe.flags.in_migrate
		or frappe.flags.in_patch
		or frappe.flags.ignore_monthly_lock
	):
		return

	config = get_lock_config()
	if not config["enabled"] or not config["locked_periods"]:
		return

	info = _get_doctype_inspection(doc.doctype)
	if not info:
		return

	if not _doc_involves_customer_or_supplier(doc, info):
		return

	date_field = info["date_field"]
	dates_to_check = []
	if doc.get(date_field):
		dates_to_check.append(doc.get(date_field))

	# Also check the previously saved date on existing docs so users cannot bypass by moving the date out of a locked month
	if not doc.is_new():
		prev_doc = doc.get_doc_before_save()
		prev_date = prev_doc.get(date_field) if prev_doc else frappe.db.get_value(doc.doctype, doc.name, date_field)
		if prev_date:
			dates_to_check.append(prev_date)

	# Also check the original document's date when amending so users cannot bypass by changing the date
	if doc.get("amended_from"):
		orig_date = frappe.db.get_value(doc.doctype, doc.amended_from, date_field)
		if orig_date:
			dates_to_check.append(orig_date)

	for check_date in dates_to_check:
		locked_period = _find_locked_period(check_date, config["locked_periods"])
		if locked_period:
			frappe.throw(
				_(
					"Monthly Lock is active for {0} {1} ({2} to {3}). "
					"Documents involving a Customer or Supplier in this locked month cannot be modified, amended, or deleted."
				).format(
					frappe.bold(locked_period["month"]),
					frappe.bold(locked_period["year"]),
					formatdate(locked_period["from_date"]),
					formatdate(locked_period["to_date"]),
				),
				MonthlyLockError,
			)
