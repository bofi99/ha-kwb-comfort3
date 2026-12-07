"""Constants for the KWB Comfort 3 integration."""

DOMAIN = "kwb_comfort3"
CONF_HOST = "host"
CONF_PORT = "port"
CONF_PELLET_KG_PER_HOUR = "pellet_kg_per_hour"
CONF_PELLET_KWH_PER_KG = "pellet_kwh_per_kg"
DEFAULT_PORT = 4196
DEFAULT_PELLET_KG_PER_HOUR = 12.0  # kg/h at 100% continuous feed screw runtime
DEFAULT_PELLET_KWH_PER_KG = 4.3    # ~4.8 kWh/kg ENplus A1 * ~90% efficiency
SIGNAL_UPDATE = f"{DOMAIN}_update"
