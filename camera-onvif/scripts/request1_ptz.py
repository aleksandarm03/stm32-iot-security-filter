import os
import requests
from ws_security import get_ws_security_header

CAMERA_IP = "192.168.60.50"  # STM32 filter; kamera iza njega je 192.168.50.10
CAMERA_PORT = "6688"
url = f"http://{CAMERA_IP}:{CAMERA_PORT}/onvif/PTZ"

# Generisanje sigurnosnog zaglavlja
ws_header = get_ws_security_header(os.environ["CAM_USER"], os.environ["CAM_PASSWORD"])

payload = f"""<?xml version="1.0" encoding="utf-8"?>
<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" 
            xmlns:tptz="http://www.onvif.org/ver20/ptz/wsdl" 
            xmlns:tt="http://www.onvif.org/ver10/schema">
{ws_header}
  <s:Body>
    <tptz:ContinuousMove>
      <tptz:ProfileToken>PROFILE_000</tptz:ProfileToken>
      <tptz:Velocity>
        <tt:PanTilt x="0.5" y="0.0" space="http://www.onvif.org/ver10/tptz/PanTiltSpaces/VelocityGenericSpace"/>
      </tptz:Velocity>
    </tptz:ContinuousMove>
  </s:Body>
</s:Envelope>"""

headers = {
  'Content-Type': 'application/soap+xml; charset=utf-8'
}

print("[*] Slanje PTZ komande...")
response = requests.post(url, headers=headers, data=payload)
print(f"Status kod: {response.status_code}")
print(response.text)