"""Make a Home Screen "gift" file for the iPhone: RabbitApp.mobileconfig

Usage (in PyCharm's Terminal, in the rabbit_app folder):
    python make_webclip.py

It packs the app's address, name and icon (docs/icon-512.png) into an Apple
configuration profile. When the person installs it on their iPhone, the app icon
appears straight on their Home Screen, opening full screen like a real app,
without them ever visiting the website or tapping "Add to Home Screen".
"""
import plistlib
import uuid
from pathlib import Path

APP_NAME = "Rabbit App"
APP_URL = "https://dabyde.github.io/rabbit_app/"
ICON = Path(__file__).parent / "docs" / "icon-512.png"
OUT = Path(__file__).parent / "RabbitApp.mobileconfig"

clip = {
    "PayloadType": "com.apple.webClip.managed",
    "PayloadVersion": 1,
    "PayloadIdentifier": "io.github.dabyde.rabbitapp.webclip",
    "PayloadUUID": str(uuid.uuid5(uuid.NAMESPACE_URL, APP_URL + "#clip")).upper(),
    "PayloadDisplayName": APP_NAME,
    "Label": APP_NAME,          # name under the icon
    "URL": APP_URL,
    "Icon": ICON.read_bytes(),  # the icon itself, built into the file
    "FullScreen": True,         # opens like an app, no Safari bars
    "IsRemovable": True,        # they can delete it like any app
    "Precomposed": True,        # use the icon exactly as drawn
}
profile = {
    "PayloadType": "Configuration",
    "PayloadVersion": 1,
    "PayloadIdentifier": "io.github.dabyde.rabbitapp",
    "PayloadUUID": str(uuid.uuid5(uuid.NAMESPACE_URL, APP_URL)).upper(),
    "PayloadDisplayName": APP_NAME,
    "PayloadDescription": "Adds " + APP_NAME + " to your Home Screen.",
    "PayloadOrganization": APP_NAME,
    "PayloadRemovalDisallowed": False,
    "PayloadContent": [clip],
}
OUT.write_bytes(plistlib.dumps(profile))
print(f"Created {OUT.name}. AirDrop it to the iPhone, or email it as an attachment.")
