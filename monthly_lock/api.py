# Copyright (c) 2026, RRS and contributors
# For license information, please see license.txt

import calendar
from datetime import date

import frappe
from frappe import _
from frappe.utils import add_days, formatdate, getdate, nowdate

from monthly_lock.monthly_lock.doctype.monthly_lock_settings.monthly_lock_settings import MONTH_MAP

INDEX_TO_MONTH = {v: k for k, v in MONTH_MAP.items()}
SNOOZE_DEFAULT_KEY = "monthly_lock_snoozed_until"


def _get_previous_month_info(ref_date=None):
	d = getdate(ref_date or nowdate())
	if d.month == 1:
		prev_year = d.year - 1
		prev_month = 12
	else:
		prev_year = d.year
		prev_month = d.month - 1

	last_day = calendar.monthrange(prev_year, prev_month)[1]
	return {
		"year": prev_year,
		"month_num": prev_month,
		"month": INDEX_TO_MONTH[prev_month],
		"from_date": date(prev_year, prev_month, 1).isoformat(),
		"to_date": date(prev_year, prev_month, last_day).isoformat(),
	}


def _user_has_popup_role(settings):
	user = frappe.session.user
	if not user or user == "Guest":
		return False

	user_roles = set(frappe.get_roles(user))
	configured = [r.strip() for r in (settings.popup_roles or "").split(",") if r.strip()]
	if configured:
		if user_roles.intersection(configured):
			return True
	# Also allow any role containing "Accounts" if popup_roles is blank
	elif any("accounts" in r.lower() for r in user_roles) or "System Manager" in user_roles:
		return True

	return False


@frappe.whitelist()
def check_monthly_lock_prompt():
	"""Return whether the current user should see the month-start lock popup."""
	if not frappe.db.table_exists("Monthly Lock Period"):
		return {"show_popup": False}

	settings = frappe.get_cached_doc("Monthly Lock Settings")
	if not settings.enabled or not settings.popup_enabled:
		return {"show_popup": False}

	if not _user_has_popup_role(settings):
		return {"show_popup": False}

	prev = _get_previous_month_info()

	# Check if previous month is already locked
	for row in settings.periods or []:
		if int(row.year) == prev["year"] and row.month == prev["month"] and row.status == "Locked":
			return {"show_popup": False}

	# Check if user clicked Remind Me Later today
	snoozed_until = frappe.defaults.get_user_default(SNOOZE_DEFAULT_KEY)
	if snoozed_until and getdate(nowdate()) < getdate(snoozed_until):
		return {"show_popup": False}

	return {
		"show_popup": True,
		"year": prev["year"],
		"month": prev["month"],
		"month_num": prev["month_num"],
		"from_date": prev["from_date"],
		"to_date": prev["to_date"],
		"from_date_formatted": formatdate(prev["from_date"]),
		"to_date_formatted": formatdate(prev["to_date"]),
	}


@frappe.whitelist()
def lock_month(year, month):
	"""Lock the specified year and month in Monthly Lock Settings."""
	settings = frappe.get_doc("Monthly Lock Settings")
	if not _user_has_popup_role(settings):
		frappe.throw(_("You are not authorized to lock monthly periods."), frappe.PermissionError)

	year = int(year)
	if isinstance(month, int) or str(month).isdigit():
		month = INDEX_TO_MONTH.get(int(month), month)

	if month not in MONTH_MAP:
		frappe.throw(_("Invalid month: {0}").format(month))

	target_row = None
	for row in settings.periods or []:
		if int(row.year) == year and row.month == month:
			target_row = row
			break

	if target_row:
		target_row.status = "Locked"
	else:
		settings.append(
			"periods",
			{
				"year": year,
				"month": month,
				"status": "Locked",
			},
		)

	settings.save(ignore_permissions=True)
	frappe.defaults.clear_user_default(SNOOZE_DEFAULT_KEY)

	return {
		"status": "Locked",
		"year": year,
		"month": month,
		"message": _("{0} {1} has been locked.").format(month, year),
	}


@frappe.whitelist()
def lock_previous_month():
	"""Lock the previous calendar month."""
	prev = _get_previous_month_info()
	return lock_month(prev["year"], prev["month"])


@frappe.whitelist()
def remind_later():
	"""Snooze the month-start lock popup until tomorrow."""
	tomorrow = add_days(nowdate(), 1)
	frappe.defaults.set_user_default(SNOOZE_DEFAULT_KEY, tomorrow)
	return {"snoozed_until": str(tomorrow)}
