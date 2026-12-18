# Copyright (c) 2026, RRS and contributors
# For license information, please see license.txt

import calendar
from datetime import date

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

MONTH_MAP = {
	"January": 1,
	"February": 2,
	"March": 3,
	"April": 4,
	"May": 5,
	"June": 6,
	"July": 7,
	"August": 8,
	"September": 9,
	"October": 10,
	"November": 11,
	"December": 12,
}

CACHE_KEY = "monthly_lock:settings_cache"


class MonthlyLockSettings(Document):
	def validate(self):
		seen = set()
		now = now_datetime()
		user = frappe.session.user
		prev_status_map = self._get_previous_status_map()

		for row in self.periods or []:
			if not row.year or row.year < 2000 or row.year > 2100:
				frappe.throw(_("Row #{0}: Please enter a valid Year between 2000 and 2100.").format(row.idx))

			month_num = MONTH_MAP.get(row.month)
			if not month_num:
				frappe.throw(_("Row #{0}: Invalid Month {1}.").format(row.idx, row.month))

			key = (int(row.year), month_num)
			if key in seen:
				frappe.throw(
					_("Duplicate period: {0} {1} appears more than once.").format(row.month, row.year)
				)
			seen.add(key)

			last_day = calendar.monthrange(int(row.year), month_num)[1]
			row.from_date = date(int(row.year), month_num, 1).isoformat()
			row.to_date = date(int(row.year), month_num, last_day).isoformat()

			prev_status = prev_status_map.get(key)
			if row.status == "Locked" and (prev_status != "Locked" or not row.locked_on):
				row.locked_by = user
				row.locked_on = now
			elif row.status == "Unlocked" and (prev_status == "Locked" or (prev_status is None and not row.unlocked_on)):
				row.unlocked_by = user
				row.unlocked_on = now

	def on_update(self):
		frappe.cache.delete_value(CACHE_KEY)

	def _get_previous_status_map(self):
		if self.is_new():
			return {}
		rows = frappe.get_all(
			"Monthly Lock Period",
			filters={"parent": self.name, "parenttype": self.doctype},
			fields=["year", "month", "status"],
		)
		return {(int(r.year), MONTH_MAP.get(r.month)): r.status for r in rows if r.month in MONTH_MAP}
