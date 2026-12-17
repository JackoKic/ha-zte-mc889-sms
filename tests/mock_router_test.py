"""Offline test against a mock MC889 (RSA key exchange + AES-GCM fields).

Run: pip install aiohttp cryptography && python tests/mock_router_test.py
"""
import asyncio, base64, hashlib, importlib.util, json, secrets, sys
import aiohttp
from aiohttp import web
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

spec = importlib.util.spec_from_file_location("zapi", str(__import__("pathlib").Path(__file__).resolve().parents[1] / "custom_components/zte_mc889_sms/api.py"))
zapi = importlib.util.module_from_spec(spec); spec.loader.exec_module(zapi)

H = lambda s: hashlib.sha256(s.encode()).hexdigest().upper()
priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = priv.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
state = dict(key=None, sent=[], logged=False, password="sekret", read=[])
VER, CR, RD, LD = "MC889V1.0", "CRV1", "RDVAL", "LDVAL"
AD = H(H(VER+CR)+RD)

def enc(plain):  # router side: iv + tag + cipher
    iv = secrets.token_bytes(12); o = AESGCM(state["key"]).encrypt(iv, plain.encode(), None)
    return base64.b64encode(iv+o[-16:]+o[:-16]).decode()
def dec(b):
    raw = base64.b64decode(b); return AESGCM(state["key"]).decrypt(raw[:12], raw[28:]+raw[12:28], None).decode()

async def get(req):
    q = req.query; cmd = q.get("cmd","")
    if cmd.startswith("wa_inner_version"):
        return web.Response(text=json.dumps(dict(wa_inner_version=VER, cr_version=CR, RD=RD, LD=LD)))
    if cmd == "web_crt_get":
        return web.Response(text=json.dumps({"result": PEM}))
    if cmd == "sms_data_total":
        assert state["logged"]
        u16 = lambda s: s.encode("utf-16-be").hex().upper()
        msgs = [dict(id="7", number="+48600100200", content="Zażółć gęślą 😀 Test", tag="1", date="26,12,17,12,43,00,+1"),
                dict(id="6", number="Orange", content="abcd", tag="0", date="26,12,16,08,00,00,+1")]
        for m in msgs:
            m["content"] = u16(m["content"]) if m["id"]=="6" and False else u16(m["content"])
            if state["key"]:
                m["content"] = enc(m["content"]); m["number"] = enc(m["number"])
        return web.Response(text=json.dumps({"messages": msgs}))
    return web.Response(text="{}")

async def post(req):
    d = await req.post(); g = d["goformId"]
    if g == "LOGIN":
        ok = d["password"] == H(H(state["password"])+LD) and d["AD"] == AD
        state["logged"] = ok
        return web.json_response({"result": "0" if ok else "3"})
    if g == "LOGOUT":
        state["logged"] = False; state["key"] = None; return web.json_response({"result":"success"})
    assert state["logged"] and d.get("AD") == AD, "bad AD / not logged"
    if g == "web_http_enstr_set":
        k = priv.decrypt(base64.b64decode(d["web_enstr"]), padding.PKCS1v15())
        state["key"] = bytes.fromhex(k.decode()); return web.json_response({"result":"success"})
    if g == "SEND_SMS":
        if not state["key"]: return web.json_response({"result":"failure"})
        num = dec(d["Number"]); body = bytes.fromhex(dec(d["MessageBody"])).decode("utf-16-be")
        state["sent"].append((num, body, d["encode_type"])); return web.json_response({"result":"success"})
    if g == "SET_MSG_READ":
        state["read"].append(d["msg_id"]); return web.json_response({"result":"success"})
    return web.json_response({"result":"failure"})

async def main():
    app = web.Application(); app.router.add_get("/goform/goform_get_cmd_process", get); app.router.add_post("/goform/goform_set_cmd_process", post)
    r = web.AppRunner(app); await r.setup(); s = web.TCPSite(r, "127.0.0.1", 18080); await s.start()
    sess = aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True))
    api = zapi.ZteMc889Api(sess, "127.0.0.1:18080", "sekret")
    async with api.session():
        msgs = await api.fetch_sms()
    print(msgs)
    assert msgs[0]["text"] == "Zażółć gęślą 😀 Test" and msgs[0]["number"] == "+48600100200" and msgs[0]["unread"]
    await api.send("+48123456789", "Test")
    await api.send("+48123456789", "Zażółć gęślą jaźń")
    print(state["sent"])
    assert state["sent"][0] == ("+48123456789","Test","GSM7_default")
    assert state["sent"][1][1] == "Zażółć gęślą jaźń" and state["sent"][1][2] == "UNICODE"
    assert state["logged"] is False
    try:
        bad = zapi.ZteMc889Api(sess, "127.0.0.1:18080", "zle"); await bad.validate()
    except zapi.ZteAuthError: print("auth error ok")
    await sess.close(); await r.cleanup(); print("ALL OK")
asyncio.run(main())
