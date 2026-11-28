"""Frontend Panel and API for managing faces and license plates in Home Assistant."""
from __future__ import annotations

import os
import re
import logging
import mimetypes
from aiohttp import web

from homeassistant.core import HomeAssistant
from homeassistant.components.http import HomeAssistantView
from homeassistant.components.frontend import (
    async_register_built_in_panel,
    async_remove_panel,
)

from .const import DOMAIN, DEFAULT_FACES_DIR
from .coordinator import RecognitionCoordinator
from .engine.orchestrator import RecognitionOrchestrator

_LOGGER = logging.getLogger(__name__)

PANEL_URL_PATH = "plate-face-manager"
PANEL_TITLE = "Gesichter & KFZ"
PANEL_ICON = "mdi:face-recognition"


def sanitize_filename(name: str) -> str:
    """Sanitize filename/foldername to prevent directory traversal."""
    return re.sub(r"[^A-Za-z0-9_\-\. ]", "", name).strip()


class PanelJsView(HomeAssistantView):
    """View to serve the custom panel frontend JavaScript."""

    url = "/api/plate_face_recognition/panel.js"
    name = "api:plate_face_recognition:panel_js"
    requires_auth = False

    def __init__(self, js_path: str) -> None:
        """Initialize view."""
        self.js_path = js_path

    async def get(self, request: web.Request) -> web.Response:
        """Serve JavaScript file."""
        if os.path.exists(self.js_path):
            with open(self.js_path, "r", encoding="utf-8") as f:
                content = f.read()
            return web.Response(text=content, content_type="application/javascript")
        return web.Response(status=404, text="Panel JS not found")


class PersonsApiView(HomeAssistantView):
    """API view to list and create persons."""

    url = "/api/plate_face_recognition/persons"
    name = "api:plate_face_recognition:persons"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    def _get_faces_dir(self) -> str:
        return self.hass.config.path(DEFAULT_FACES_DIR)

    def _get_active_orchestrator(self) -> RecognitionOrchestrator | None:
        domain_data = self.hass.data.get(DOMAIN, {})
        for key, val in domain_data.items():
            if isinstance(val, dict) and "orchestrator" in val:
                return val["orchestrator"]
        return None

    async def get(self, request: web.Request) -> web.Response:
        """Get all persons, their photos, and plates."""
        faces_dir = self._get_faces_dir()
        orch = self._get_active_orchestrator()

        persons_data = []
        if os.path.exists(faces_dir):
            for entry in os.scandir(faces_dir):
                if entry.is_dir() and not entry.name.startswith("."):
                    person_name = entry.name
                    photos = []
                    for img_file in os.scandir(entry.path):
                        if img_file.is_file() and img_file.name.lower().endswith(
                            (".jpg", ".jpeg", ".png", ".webp")
                        ):
                            photos.append(
                                {
                                    "filename": img_file.name,
                                    "url": f"/api/plate_face_recognition/photo/{person_name}/{img_file.name}",
                                }
                            )

                    # Get registered plates for this person
                    plates = []
                    if orch:
                        for pl, owner in orch.person_manager._plate_mappings.items():
                            if owner == person_name:
                                plates.append(pl)

                    persons_data.append(
                        {
                            "name": person_name,
                            "photos": photos,
                            "plates": plates,
                        }
                    )

        persons_data.sort(key=lambda x: x["name"].lower())
        return self.json({"persons": persons_data})

    async def post(self, request: web.Request) -> web.Response:
        """Create a new person folder."""
        data = await request.json()
        name = sanitize_filename(data.get("name", ""))
        if not name:
            return self.json({"error": "Invalid person name"}, status_code=400)

        person_dir = os.path.join(self._get_faces_dir(), name)
        os.makedirs(person_dir, exist_ok=True)
        return self.json({"success": True, "name": name})


class PersonDeleteApiView(HomeAssistantView):
    """API view to delete a person."""

    url = "/api/plate_face_recognition/persons/{person}"
    name = "api:plate_face_recognition:delete_person"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def delete(self, request: web.Request, person: str) -> web.Response:
        """Delete a person and all their photos."""
        clean_name = sanitize_filename(person)
        faces_dir = self.hass.config.path(DEFAULT_FACES_DIR)
        person_dir = os.path.join(faces_dir, clean_name)

        if os.path.exists(person_dir):
            import shutil

            await self.hass.async_add_executor_job(shutil.rmtree, person_dir)

            # Reload faces
            domain_data = self.hass.data.get(DOMAIN, {})
            for key, val in domain_data.items():
                if isinstance(val, dict) and "orchestrator" in val:
                    orch = val["orchestrator"]
                    await orch.person_manager.async_load_faces(orch.face_engine)

            return self.json({"success": True})
        return self.json({"error": "Person not found"}, status_code=404)


class PhotoServeApiView(HomeAssistantView):
    """API view to serve a face photo."""

    url = "/api/plate_face_recognition/photo/{person}/{filename}"
    name = "api:plate_face_recognition:serve_photo"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, person: str, filename: str) -> web.Response:
        """Serve photo file."""
        clean_person = sanitize_filename(person)
        clean_file = sanitize_filename(filename)

        faces_dir = self.hass.config.path(DEFAULT_FACES_DIR)
        file_path = os.path.join(faces_dir, clean_person, clean_file)

        if not os.path.exists(file_path):
            return web.Response(status=404, text="Photo not found")

        content_type, _ = mimetypes.guess_type(file_path)
        content_type = content_type or "image/jpeg"

        with open(file_path, "rb") as f:
            data = f.read()
        return web.Response(body=data, content_type=content_type)


class PhotoDeleteApiView(HomeAssistantView):
    """API view to delete a photo."""

    url = "/api/plate_face_recognition/photo/{person}/{filename}"
    name = "api:plate_face_recognition:delete_photo"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def delete(self, request: web.Request, person: str, filename: str) -> web.Response:
        """Delete a photo file."""
        clean_person = sanitize_filename(person)
        clean_file = sanitize_filename(filename)

        faces_dir = self.hass.config.path(DEFAULT_FACES_DIR)
        file_path = os.path.join(faces_dir, clean_person, clean_file)

        if os.path.exists(file_path):
            os.remove(file_path)

            # Reload faces
            domain_data = self.hass.data.get(DOMAIN, {})
            for key, val in domain_data.items():
                if isinstance(val, dict) and "orchestrator" in val:
                    orch = val["orchestrator"]
                    await orch.person_manager.async_load_faces(orch.face_engine)

            return self.json({"success": True})
        return self.json({"error": "Photo not found"}, status_code=404)


class UploadPhotoApiView(HomeAssistantView):
    """API view to upload a face photo for a person."""

    url = "/api/plate_face_recognition/upload"
    name = "api:plate_face_recognition:upload"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def post(self, request: web.Request) -> web.Response:
        """Handle multipart photo upload."""
        reader = await request.multipart()
        person_name = ""
        filename = ""
        file_bytes = b""

        while True:
            part = await reader.next()
            if part is None:
                break
            if part.name == "person":
                person_name = (await part.text()).strip()
            elif part.name == "file":
                filename = sanitize_filename(part.filename or "face.jpg")
                file_bytes = await part.read()

        clean_person = sanitize_filename(person_name)
        if not clean_person or not file_bytes:
            return self.json({"error": "Missing person or file"}, status_code=400)

        faces_dir = self.hass.config.path(DEFAULT_FACES_DIR)
        target_dir = os.path.join(faces_dir, clean_person)
        os.makedirs(target_dir, exist_ok=True)

        target_file = os.path.join(target_dir, filename)
        with open(target_file, "wb") as f:
            f.write(file_bytes)

        _LOGGER.info("Saved face photo %s for %s", filename, clean_person)

        # Trigger reload of faces
        domain_data = self.hass.data.get(DOMAIN, {})
        for key, val in domain_data.items():
            if isinstance(val, dict) and "orchestrator" in val:
                orch = val["orchestrator"]
                await orch.person_manager.async_load_faces(orch.face_engine)

        return self.json({"success": True, "filename": filename})


class PlatesApiView(HomeAssistantView):
    """API view to add or remove plates."""

    url = "/api/plate_face_recognition/plates"
    name = "api:plate_face_recognition:plates"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def post(self, request: web.Request) -> web.Response:
        """Register or unregister a plate."""
        data = await request.json()
        plate = data.get("plate", "")
        person = data.get("person", "")
        action = data.get("action", "add")  # "add" or "remove"

        domain_data = self.hass.data.get(DOMAIN, {})
        for key, val in domain_data.items():
            if isinstance(val, dict) and "orchestrator" in val:
                orch = val["orchestrator"]
                if action == "add" and plate and person:
                    orch.person_manager.register_plate(plate, person)
                elif action == "remove" and plate:
                    orch.person_manager.unregister_plate(plate)

        return self.json({"success": True})


async def async_register_panel(hass: HomeAssistant) -> None:
    """Register the sidebar panel and API views."""
    if hass.data.get(DOMAIN, {}).get("_panel_registered"):
        return

    js_path = os.path.join(os.path.dirname(__file__), "frontend", "panel.js")

    # Register HTTP views
    try:
        hass.http.register_view(PanelJsView(js_path))
        hass.http.register_view(PersonsApiView(hass))
        hass.http.register_view(PersonDeleteApiView(hass))
        hass.http.register_view(PhotoServeApiView(hass))
        hass.http.register_view(PhotoDeleteApiView(hass))
        hass.http.register_view(UploadPhotoApiView(hass))
        hass.http.register_view(PlatesApiView(hass))
    except Exception as err:
        _LOGGER.debug("HTTP views already registered or error: %s", err)

    # Register frontend sidebar panel
    try:
        async_register_built_in_panel(
            hass,
            component_name="custom",
            sidebar_title=PANEL_TITLE,
            sidebar_icon=PANEL_ICON,
            url_path=PANEL_URL_PATH,
            config={
                "_panel_custom": {
                    "name": "plate-face-panel",
                    "module_url": "/api/plate_face_recognition/panel.js",
                }
            },
            require_admin=False,
        )
        hass.data.setdefault(DOMAIN, {})["_panel_registered"] = True
        _LOGGER.info("Registered Plate & Face sidebar panel at /%s", PANEL_URL_PATH)
    except Exception as err:
        _LOGGER.warning("Could not register sidebar panel: %s", err)


async def async_unregister_panel(hass: HomeAssistant) -> None:
    """Unregister the sidebar panel."""
    try:
        async_remove_panel(hass, PANEL_URL_PATH)
        if DOMAIN in hass.data and "_panel_registered" in hass.data[DOMAIN]:
            del hass.data[DOMAIN]["_panel_registered"]
    except Exception as err:
        _LOGGER.warning("Could not unregister sidebar panel: %s", err)
