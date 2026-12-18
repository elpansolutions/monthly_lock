// Copyright (c) 2026, RRS and contributors
// For license information, please see license.txt

(function () {
	let prompt_checked = false;

	function show_monthly_lock_dialog(info) {
		const d = new frappe.ui.Dialog({
			title: __("Monthly Lock Reminder"),
			fields: [
				{
					fieldtype: "HTML",
					fieldname: "message_html",
					options: `<p>${__(
						"A new month has started. Do you want to lock <b>{0} {1}</b> ({2} to {3})?",
						[info.month, info.year, info.from_date_formatted, info.to_date_formatted]
					)}</p>
					<p class="text-muted">${__(
						"Once locked, documents involving a Customer or Supplier in {0} {1} cannot be created, edited, amended, cancelled, or deleted. You can unlock it anytime from Monthly Lock Settings.",
						[info.month, info.year]
					)}</p>`,
				},
			],
			primary_action_label: __("Lock {0} {1}", [info.month, info.year]),
			primary_action() {
				frappe.call({
					method: "monthly_lock.api.lock_month",
					args: {
						year: info.year,
						month: info.month,
					},
					freeze: true,
					callback(r) {
						d.hide();
						if (r.message) {
							frappe.show_alert({
								message: r.message.message || __("Month locked."),
								indicator: "green",
							});
						}
					},
				});
			},
			secondary_action_label: __("Remind Me Later"),
			secondary_action() {
				frappe.call({
					method: "monthly_lock.api.remind_later",
					callback() {
						d.hide();
						frappe.show_alert({
							message: __("We will remind you again tomorrow."),
							indicator: "blue",
						});
					},
				});
			},
		});
		d.show();
	}

	function check_monthly_lock_prompt() {
		if (prompt_checked || !window.frappe || !frappe.session || frappe.session.user === "Guest") {
			return;
		}
		prompt_checked = true;

		frappe.call({
			method: "monthly_lock.api.check_monthly_lock_prompt",
			callback(r) {
				if (r.message && r.message.show_popup) {
					show_monthly_lock_dialog(r.message);
				}
			},
		});
	}

	$(document).on("startup", check_monthly_lock_prompt);
	$(document).ready(function () {
		if (window.frappe && frappe.boot) {
			setTimeout(check_monthly_lock_prompt, 800);
		}
	});
})();
