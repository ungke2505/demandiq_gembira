app_name = "gembira_demandiq"
app_title = "Gembira DemandIQ"
app_publisher = "ItechGembira"
app_description = "Demand Forecasting and Inventory Intelligence Platform"
app_email = "itechgembira@gmail.com"
app_license = "MIT"

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/gembira_demandiq/css/gembira_demandiq.css"
# app_include_js = "/assets/gembira_demandiq/js/gembira_demandiq.js"

# include js, css files in header of web template
# web_include_css = "/assets/gembira_demandiq/css/gembira_demandiq.css"
# web_include_js = "/assets/gembira_demandiq/js/gembira_demandiq.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "gembira_demandiq/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "gembira_demandiq.utils.jinja_methods",
# 	"filters": "gembira_demandiq.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "gembira_demandiq.install.before_install"
# after_install = "gembira_demandiq.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "gembira_demandiq.uninstall.before_uninstall"
# after_uninstall = "gembira_demandiq.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "gembira_demandiq.utils.before_app_install"
# after_app_install = "gembira_demandiq.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "gembira_demandiq.utils.before_app_uninstall"
# after_app_uninstall = "gembira_demandiq.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "gembira_demandiq.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"gembira_demandiq.tasks.all"
# 	],
# 	"daily": [
# 		"gembira_demandiq.tasks.daily"
# 	],
# 	"hourly": [
# 		"gembira_demandiq.tasks.hourly"
# 	],
# 	"weekly": [
# 		"gembira_demandiq.tasks.weekly"
# 	],
# 	"monthly": [
# 		"gembira_demandiq.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "gembira_demandiq.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "gembira_demandiq.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "gembira_demandiq.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["gembira_demandiq.utils.before_request"]
# after_request = ["gembira_demandiq.utils.after_request"]

# Job Events
# ----------
# before_job = ["gembira_demandiq.utils.before_job"]
# after_job = ["gembira_demandiq.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"gembira_demandiq.auth.validate"
# ]
