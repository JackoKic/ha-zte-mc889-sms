"""Constants for the ZTE MC889 SMS integration."""
from datetime import timedelta

DOMAIN = "zte_mc889_sms"
CONF_MARK_READ = "mark_read"
CONF_SCAN_INTERVAL = "scan_interval"
SCAN_INTERVAL_OPTIONS = [60, 300, 3600]  # seconds: 1 min, 5 min, 1 h
DEFAULT_SCAN_INTERVAL = timedelta(seconds=60)
