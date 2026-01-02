
class FrappeFCM {
    constructor() {
        this.messaging = null;
        this.fcm_config = null;
        this.vapid_key = null;
        this.initialized = false;
    }

    async init() {
        if (this.initialized) return;

        // Fetch config from Frappe
        try {
            const r = await frappe.db.get_doc('FCM Settings', 'FCM Settings');
            if (r && r.api_key) {
                this.fcm_config = {
                    apiKey: r.api_key,
                    authDomain: r.auth_domain,
                    projectId: r.project_id,
                    storageBucket: r.storage_bucket,
                    messagingSenderId: r.messaging_sender_id,
                    appId: r.app_id,
                    measurementId: r.measurement_id
                };
                this.vapid_key = r.vapid_key;
                this.setupFirebase();
            }
        } catch (e) {
            console.error("FCM: Settings not found or error loading settings", e);
        }
    }

    async setupFirebase() {
        if (typeof firebase === 'undefined') {
            try {
                // Load sequentially to avoid 'INTERNAL' undefined errors
                await this.loadScript('https://www.gstatic.com/firebasejs/9.22.0/firebase-app-compat.js');
                await this.loadScript('https://www.gstatic.com/firebasejs/9.22.0/firebase-messaging-compat.js');

                // Small delay to ensure scripts are parsed
                setTimeout(() => this.initializeMessaging(), 500);
            } catch (e) {
                console.error("FCM: Script load failed", e);
            }
        } else {
            this.initializeMessaging();
        }
    }

    loadScript(url) {
        return new Promise((resolve, reject) => {
            console.log(`FCM: Loading script ${url}`);
            const script = document.createElement('script');
            script.src = url;
            script.async = true;
            script.onload = () => {
                console.log(`FCM: Loaded ${url}`);
                resolve();
            };
            script.onerror = reject;
            document.head.appendChild(script);
        });
    }

    initializeMessaging() {
        console.log("FCM: Setting up messaging...");
        if (firebase.apps.length === 0) {
            firebase.initializeApp(this.fcm_config);
        }

        try {
            this.messaging = firebase.messaging();

            // Handle foreground messages
            this.messaging.onMessage((payload) => {
                console.log("FCM: Foreground message received", payload);

                // Show a desktop notification even if in foreground
                const notificationTitle = payload.notification.title;
                const notificationOptions = {
                    body: payload.notification.body,
                    icon: '/assets/firebase_notifications/images/notification-icon.png'
                };

                // Use the standard Browser Notification API
                if (Notification.permission === "granted") {
                    new Notification(notificationTitle, notificationOptions);
                }

                // Also show a Frappe alert for good measure
                frappe.show_alert({
                    message: `<b>${notificationTitle}</b>: ${payload.notification.body}`,
                    indicator: 'blue'
                });
            });

            // Firebase v9 compat finds the SW at /firebase-messaging-sw.js automatically
            // We just need to request permission and get the token
            this.initialized = true;
            this.requestPermission();

        } catch (e) {
            console.warn("FCM: Messaging not supported in this browser", e);
        }
    }

    async requestPermission() {
        try {
            const permission = await Notification.requestPermission();
            if (permission === 'granted') {
                this.getToken();
            } else {
                console.warn("FCM: Notification permission denied");
            }
        } catch (e) {
            console.error("FCM: Error requesting permission", e);
        }
    }

    async getToken() {
        console.log("FCM: Requesting token with VAPID key:", this.vapid_key);
        try {
            const currentToken = await this.messaging.getToken({
                vapidKey: this.vapid_key
            });
            if (currentToken) {
                console.log("FCM: Token received:", currentToken);
                this.saveToken(currentToken);
            } else {
                console.warn('FCM: No registration token available. Request permission to generate one.');
            }
        } catch (err) {
            console.error('FCM: An error occurred while retrieving token. ', err);
        }
    }

    saveToken(token) {
        // Save to Frappe via API
        frappe.call({
            method: 'firebase_notifications.firebase_notifications.api.register_fcm_token',
            args: {
                token: token,
                device_type: 'Web'
            },
            callback: (r) => {
                if (!r.exc) {
                    console.log("FCM: Token registered successfully");
                }
            }
        });
    }
}

// Initialize on desk load
$(document).on('app_ready', () => {
    if (frappe.session.user !== 'Guest') {
        window.frappe_fcm = new FrappeFCM();
        window.frappe_fcm.init();
    }
});
