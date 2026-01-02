import frappe
import firebase_admin
from firebase_admin import credentials, messaging
import json

@frappe.whitelist()
def register_fcm_token(token, device_type="Web"):
	"""
	Register a new FCM token for the current user.
	"""
	if not frappe.session.user or frappe.session.user == "Guest":
		frappe.throw("Login required to register device token", frappe.PermissionError)

	user = frappe.session.user
	
	# Check if token already exists for this user
	exists = frappe.db.exists("FCM Device Token", {"fcm_token": token})
	
	if exists:
		doc = frappe.get_doc("FCM Device Token", exists)
		doc.user = user
		doc.device_type = device_type
		doc.last_active = frappe.utils.now_datetime()
		doc.enabled = 1
		doc.save(ignore_permissions=True)
	else:
		doc = frappe.new_doc("FCM Device Token")
		doc.user = user
		doc.device_type = device_type
		doc.fcm_token = token
		doc.last_active = frappe.utils.now_datetime()
		doc.enabled = 1
		doc.insert(ignore_permissions=True)
	
	return {"status": "success", "message": "Token registered successfully"}

def get_firebase_app():
	"""
	Initialize Firebase Admin SDK (Singleton).
	"""
	try:
		return firebase_admin.get_app()
	except ValueError:
		# App not initialized yet
		settings = frappe.get_single("FCM Settings")
		if not settings.service_account_json:
			frappe.log_error("FCM Service Account JSON not configured in FCM Settings", "Firebase Notification Error")
			return None
		
		try:
			service_account_info = json.loads(settings.get_password("service_account_json"))
			cred = credentials.Certificate(service_account_info)
			return firebase_admin.initialize_app(cred)
		except Exception as e:
			frappe.log_error(frappe.get_traceback(), "Firebase Init Error")
			return None

@frappe.whitelist()
def send_push_notification(users=None, title=None, body=None, data=None, topic=None):
	"""
	Send push notification to specific users or a topic.
	'users' can be a string (single user) or a list of users.
	"""
	app = get_firebase_app()
	if not app:
		return {"status": "error", "message": "Firebase not initialized"}

	if not title or not body:
		return {"status": "error", "message": "Title and Body are required"}

	if data and isinstance(data, str):
		try:
			data = json.loads(data)
		except:
			pass
	
	# Convert all data values to strings (FCM requirement)
	if data:
		data = {key: str(value) for key, value in data.items()}

	notification = messaging.Notification(
		title=title,
		body=body
	)

	results = []

	if topic:
		message = messaging.Message(
			notification=notification,
			data=data,
			topic=topic
		)
		try:
			response = messaging.send(message)
			results.append({"topic": topic, "response": response})
		except Exception as e:
			frappe.log_error(frappe.get_traceback(), f"FCM Topic Send Error: {topic}")
			results.append({"topic": topic, "error": str(e)})
	
	elif users:
		# Parse JSON if users is passed as a stringified list
		if isinstance(users, str) and users.startswith("["):
			try:
				users = json.loads(users)
			except:
				users = [users]
		elif isinstance(users, str):
			users = [users]
		
		# Get all active tokens for these users
		tokens = frappe.get_all("FCM Device Token", 
			filters={"user": ["in", users], "enabled": 1}, 
			fields=["name", "fcm_token", "user"]
		)
		
		if not tokens:
			return {"status": "success", "message": "No active tokens found for specified users"}
		
		# Send individual messages
		for t in tokens:
			message = messaging.Message(
				notification=notification,
				data=data,
				token=t.fcm_token
			)
			try:
				messaging.send(message)
				results.append({"user": t.user, "success": True})
			except Exception as e:
				error_code = getattr(e, 'code', str(e))
				if any(code in str(error_code) for code in ['registration-token-not-registered', 'invalid-registration-token']):
					frappe.db.set_value("FCM Device Token", t.name, "enabled", 0)
				else:
					frappe.log_error(frappe.get_traceback(), f"FCM Send Error for user {t.user}")
				results.append({"user": t.user, "error": str(e), "success": False})

	return {"status": "success", "results": results}

def notify_sales_order_submit(doc, method=None):
	"""
	Notifies the Owner and all Sales Managers when a Sales Order is submitted.
	"""
	title = f"🚀 Sales Order Submitted: {doc.name}"
	body = f"Customer: {doc.customer} | Total: {doc.get_formatted('grand_total')}"
	
	# Get all users with Sales Manager role
	sales_managers = frappe.get_all("Has Role", filters={"role": "Sales Manager"}, fields=["parent"])
	recipients = [m.parent for m in sales_managers]
	recipients.append(doc.owner) # Also notify the person who created it
	
	send_push_notification(
		users=list(set(recipients)), # Unique list
		title=title,
		body=body,
		data={
			"click_action": f"/app/sales-order/{doc.name}",
			"doctype": "Sales Order",
			"docname": doc.name
		}
	)

def send_notification_log_to_fcm(doc, method=None):
	"""
	Global Handler: Pushes every 'Notification Log' entry to FCM.
	This covers assignments, mentions, system alerts, etc.
	"""
	# strip_html to make it clean for the push notification body
	from frappe.utils import strip_html
	
	title = doc.subject or "New Notification"
	body = strip_html(doc.email_content) if doc.email_content else ""
	
	# If body is too long for FCM, truncate it
	if len(body) > 150:
		body = body[:147] + "..."
		
	# Prepare the click action path
	click_action = "/"
	if doc.document_type and doc.document_name:
		# Convert DocType to slug format for the URL if needed, but Frappe desk handles names
		click_action = f"/app/{doc.document_type.lower().replace(' ', '-')}/{doc.document_name}"

	send_push_notification(
		users=[doc.for_user],
		title=title,
		body=body,
		data={
			"click_action": click_action,
			"doctype": doc.document_type,
			"docname": doc.document_name,
			"notification_id": doc.name
		}
	)

def clear_old_tokens():
	"""
	Scheduler Job: Disable tokens that haven't been active for more than 45 days.
	"""
	from datetime import datetime, timedelta
	cutoff = datetime.now() - timedelta(days=45)
	
	frappe.db.sql("""
		UPDATE `tabFCM Device Token` 
		SET enabled = 0 
		WHERE last_active < %s OR last_active IS NULL
	""", (cutoff))
	
	frappe.logger().info("FCM: Cleared old device tokens")
