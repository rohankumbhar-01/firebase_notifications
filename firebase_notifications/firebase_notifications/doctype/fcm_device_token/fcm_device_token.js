
frappe.ui.form.on('FCM Device Token', {
    refresh: function (frm) {
        if (frm.doc.enabled) {
            frm.add_custom_button(__('Send Test Notification'), function () {
                frappe.call({
                    method: 'firebase_notifications.firebase_notifications.api.send_push_notification',
                    args: {
                        users: [frm.doc.user],
                        title: 'Test Notification',
                        body: 'Great news! Your ERPNext Push Notification system is now live.',
                        data: {
                            click_action: '/app/fcm-device-token'
                        }
                    },
                    callback: function (r) {
                        if (!r.exc) {
                            frappe.show_alert({ message: __('Test notification sent!'), indicator: 'green' });
                        }
                    }
                });
            });
        }
    }
});
