import os
import requests
from ws_security import get_ws_security_header

CAMERA_IP = "192.168.60.50"  # STM32 filter; kamera iza njega je 192.168.50.10
CAMERA_PORT = "6688"
url = f"http://{CAMERA_IP}:{CAMERA_PORT}/onvif/PTZ"

ws_header = get_ws_security_header(os.environ["CAM_USER"], os.environ["CAM_PASSWORD"])

payload = f"""<?xml version="1.0" encoding="utf-8"?>
<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" 
            xmlns:tds="http://www.onvif.org/ver10/device/wsdl">
{ws_header}
  <s:Body>
    <tds:SystemReboot/>
  </s:Body>
</s:Envelope>"""

headers = {
  'Content-Type': 'application/soap+xml; charset=utf-8'
}

print("[*] Slanje SystemReboot komande...")
response = requests.post(url, headers=headers, data=payload)
print(f"Status kod: {response.status_code}")
print(response.text)