"""Constants for the Plate & Face Recognition integration."""

DOMAIN = "plate_face_recognition"

# Configuration options
CONF_CAMERA_ENTITY = "camera_entity"
CONF_TRIGGER_ENTITY = "trigger_entity"
CONF_MODE = "mode"
CONF_RTSP_URL = "rtsp_url"
CONF_INTERVAL = "interval"
CONF_BURST_COUNT = "burst_count"
CONF_BURST_INTERVAL = "burst_interval"
CONF_FACES_DIR = "faces_dir"
CONF_PLATE_MAPPINGS = "plate_mappings"
CONF_FACE_CONFIDENCE = "face_confidence"
CONF_PLATE_CONFIDENCE = "plate_confidence"

# Operation Modes
MODE_TRIGGER = "trigger"
MODE_INTERVAL = "interval"
MODE_RTSP = "rtsp"

# Default values
DEFAULT_MODE = MODE_TRIGGER
DEFAULT_FACES_DIR = "faces"
DEFAULT_INTERVAL = 5
DEFAULT_BURST_COUNT = 4
DEFAULT_BURST_INTERVAL = 0.4
DEFAULT_FACE_CONFIDENCE = 0.60
DEFAULT_PLATE_CONFIDENCE = 0.60

# Events
EVENT_DETECTION = "plate_face_recognition_detection"

# Detection types
DETECTION_TYPE_PLATE = "plate"
DETECTION_TYPE_FACE = "face"
DETECTION_TYPE_PERSON = "person"

# Attributes
ATTR_PERSON = "person"
ATTR_PLATE = "plate"
ATTR_CONFIDENCE = "confidence"
ATTR_DETECTION_TYPE = "detection_type"
ATTR_CAMERA_ID = "camera_id"
ATTR_BOUNDING_BOX = "bounding_box"
ATTR_LAST_SEEN = "last_seen"
ATTR_KNOWN = "known"
