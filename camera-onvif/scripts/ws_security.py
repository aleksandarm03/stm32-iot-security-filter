import base64
import hashlib
import os
import datetime

def get_ws_security_header(username, password):
    # 1. Generisanje Nonce (nasumični string od 16 bajtova)
    nonce_bytes = os.urandom(16)
    nonce_base64 = base64.b64encode(nonce_bytes).decode('utf-8')

    # 2. Generisanje Timestamp-a u ISO formatu (UTC)
    created = datetime.datetime.utcnow().isoformat(timespec='milliseconds') + 'Z'

    # 3. Generisanje Password Digest-a (Base64(SHA1(Nonce + Created + Password)))
    sha1 = hashlib.sha1()
    sha1.update(nonce_bytes)
    sha1.update(created.encode('utf-8'))
    sha1.update(password.encode('utf-8'))
    digest_base64 = base64.b64encode(sha1.digest()).decode('utf-8')

    # 4. Kreiranje XML Headera
    header = f"""
  <s:Header>
    <Security s:mustUnderstand="1" xmlns="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd">
      <UsernameToken>
        <Username>{username}</Username>
        <Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest">{digest_base64}</Password>
        <Nonce EncodingType="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary">{nonce_base64}</Nonce>
        <Created xmlns="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd">{created}</Created>
      </UsernameToken>
    </Security>
  </s:Header>"""
    return header