import json, flask
from flask.sessions import SecureCookieSessionInterface
app = flask.Flask("x"); app.secret_key = json.load(open("/etc/mininas/config.json"))["secret"]
print(SecureCookieSessionInterface().get_signing_serializer(app).dumps({"user": "admin", "gen": int(json.load(open("/etc/mininas/config.json")).get("sess_gen") or 0), "_permanent": True}))
