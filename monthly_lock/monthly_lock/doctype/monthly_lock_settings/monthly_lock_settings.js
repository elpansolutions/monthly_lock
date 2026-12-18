// Copyright (c) 2026, RRS and contributors
// For license information, please see license.txt

const MONTH_NAMES = [
	"January",
	"February",
	"March",
	"April",
	"May",
	"June",
	"July",
	"August",
	"September",
	"October",
	"November",
	"December",
];

frappe.ui.form.on("Monthly Lock Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Lock Previous Month"), () => {
			frappe.call({
				method: "monthly_lock.api.lock_previous_month",
				freeze: true,
				callback(r) {
					if (r.message) {
						frappe.show_alert({
							message: r.message.message || __("Previous month locked."),
							indicator: "green",
						});
						frm.reload_doc();
					}
				},
			});
		});
	},
});

frappe.ui.form.on("Monthly Lock Period", {
	year(frm, cdt, cdn) {
		update_period_dates(cdt, cdn);
	},
	month(frm, cdt, cdn) {
		update_period_dates(cdt, cdn);
	},
});

function update_period_dates(cdt, cdn) {
	const row = locals[cdt][cdn];
	const month_idx = MONTH_NAMES.indexOf(row.month);
	if (!row.year || month_idx === -1) {
		return;
	}
	const year = cint(row.year);
	const month_num = month_idx + 1;
	const from_date = `${year}-${String(month_num).padStart(2, "0")}-01`;
	const last_day = new Date(year, month_num, 0).getDate();
	const to_date = `${year}-${String(month_num).padStart(2, "0")}-${String(last_day).padStart(2, "0")}`;
	frappe.model.set_value(cdt, cdn, "from_date", from_date);
	frappe.model.set_value(cdt, cdn, "to_date", to_date);
}
