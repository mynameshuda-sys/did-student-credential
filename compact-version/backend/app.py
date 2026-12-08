"""Decentralized student ID prototype - Flask backend (issuer, wallet claim, verifier).

Run from the project root:  python -m flask --app backend/app.py run --host 127.0.0.1 --port 5000

Credential recipe: hash = keccak256(RFC 8785 canonical JSON without "proof");
signature = EIP-191 personal-sign of the hash with the issuer key. Only established
libraries are used (jcs, eth-account, web3). No personal data goes on-chain or into logs.
"""
from __future__ import annotations

import hashlib, hmac, json, os, re, secrets, sqlite3, threading, time, uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

import jcs
from dotenv import load_dotenv
from eth_account import Account
from eth_account.messages import encode_defunct
from flask import Flask, current_app, g, jsonify, render_template, request
from web3 import Web3
from web3.exceptions import ContractLogicError
from werkzeug.exceptions import HTTPException

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DID_RE = re.compile(r"^did:ethr:0x7a69:(0x[0-9a-fA-F]{40})$")  # 0x7a69 = chain ID 31337
HASH_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")
SIG_RE = re.compile(r"^0x[0-9a-fA-F]{130}$")
UUID_RE = re.compile(r"^urn:uuid:[0-9a-f-]{36}$")
TEXT_RE = re.compile(r"^[A-Za-z0-9 .,&'()/\-]{1,80}$")
STUDENT_ID_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{2,31}$")
TIME_FMT = "%Y-%m-%dT%H:%M:%SZ"
CLAIMS = ("studentId", "institution", "programme", "enrollmentStatus")
ENROLLMENT = ("enrolled", "graduated", "suspended", "withdrawn")
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")

# ------------------------------------------------------------------ credentials
def did_for(address: str) -> str:
    return "did:ethr:0x7a69:" + Web3.to_checksum_address(address)


def address_of(did) -> str:
    m = DID_RE.match(did) if isinstance(did, str) else None
    if not m:
        raise ValueError("not a did:ethr:0x7a69:<address> DID")
    return Web3.to_checksum_address(m.group(1))


def keccak_json(obj) -> str:
    return Web3.to_hex(Web3.keccak(jcs.canonicalize(obj)))


def credential_hash(cred: dict) -> str:
    return keccak_json({k: v for k, v in cred.items() if k != "proof"})


def sign(hash_hex: str, key: str) -> str:
    return Web3.to_hex(Account.sign_message(encode_defunct(primitive=Web3.to_bytes(hexstr=hash_hex)), key).signature)


def signer_of(hash_hex: str, signature: str) -> str:
    return Account.recover_message(encode_defunct(primitive=Web3.to_bytes(hexstr=hash_hex)), signature=signature)


def holder_payload(cred_hash: str, holder: str, nonce: str, request_id: str) -> dict:
    """The flat object the wallet signs; for flat ASCII objects JCS == key-sorted JSON.stringify."""
    return {"credentialHash": cred_hash, "holder": holder, "nonce": nonce, "requestId": request_id, "type": "HolderProof"}


def make_credential(issuer_key, holder_did, student_id, institution, programme, status, days, start=None) -> dict:
    start = (start or datetime.now(timezone.utc)).replace(microsecond=0)
    issuer_did = did_for(Account.from_key(issuer_key).address)
    cred = {
        "@context": ["https://www.w3.org/ns/credentials/v2"],
        "id": f"urn:uuid:{uuid.uuid4()}",  # random, so the on-chain hash cannot be guessed
        "type": ["VerifiableCredential", "StudentCredential"],
        "issuer": issuer_did,
        "validFrom": start.strftime(TIME_FMT),
        "validUntil": (start + timedelta(days=days)).strftime(TIME_FMT),
        "credentialSubject": {"id": holder_did, "studentId": student_id, "institution": institution,
                              "programme": programme, "enrollmentStatus": status},
    }
    h = credential_hash(cred)
    cred["proof"] = {"type": "EthereumEip191Signature", "created": cred["validFrom"],
                     "verificationMethod": issuer_did + "#controller", "proofPurpose": "assertionMethod",
                     "credentialHash": h, "proofValue": sign(h, issuer_key)}
    return cred


# ------------------------------------------------------------------ blockchain
class ChainDown(Exception):
    """Node unreachable or contract missing: callers fail closed."""


class Revert(Exception):
    """The contract rejected a transaction; str(e) is the custom error name."""


class Chain:
    def __init__(self, rpc_url, deployment_file, abi_file):
        self.w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 5}))
        self.deployment_file, self.lock = Path(deployment_file), threading.Lock()
        self.abi = json.loads(Path(abi_file).read_text(encoding="utf-8"))
        self.errors = {Web3.to_hex(Web3.keccak(text=f"{e['name']}({','.join(i['type'] for i in e['inputs'])})")[:4]): e["name"]
                       for e in self.abi if e["type"] == "error"}

    def contract(self):  # re-read every time, so a redeploy is picked up
        try:
            dep = json.loads(self.deployment_file.read_text(encoding="utf-8"))
        except OSError as exc:
            raise ChainDown("not deployed") from exc
        return self.w3.eth.contract(address=dep["address"], abi=self.abi), dep

    def read(self, fn, *args):
        try:
            return getattr(self.contract()[0].functions, fn)(*args).call()
        except ChainDown:
            raise
        except Exception as exc:
            raise ChainDown(type(exc).__name__) from exc

    def send(self, key, fn, *args) -> str:
        acct = Account.from_key(key)
        with self.lock:  # one transaction at a time, so nonces never collide
            try:
                tx = getattr(self.contract()[0].functions, fn)(*args).build_transaction(
                    {"from": acct.address, "chainId": 31337, "nonce": self.w3.eth.get_transaction_count(acct.address, "pending")})
                tx_hash = self.w3.eth.send_raw_transaction(acct.sign_transaction(tx).raw_transaction)
                receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=30)
            except ContractLogicError as exc:
                data = exc.data if isinstance(exc.data, str) else ""
                raise Revert(self.errors.get(data[:10].lower(), "Rejected")) from exc
            except ChainDown:
                raise
            except Exception as exc:
                raise ChainDown(type(exc).__name__) from exc
        if receipt["status"] != 1:
            raise Revert("TransactionFailed")
        return Web3.to_hex(tx_hash)

    def events(self) -> list[dict]:
        try:
            c, dep = self.contract()
            out = []
            for name in ("IssuerRegistered", "IssuerDeactivated", "CredentialIssued", "CredentialRevoked"):
                for log in getattr(c.events, name)().get_logs(from_block=dep.get("blockNumber", 0)):
                    args = {k: Web3.to_hex(v) if isinstance(v, bytes) else v for k, v in log["args"].items()}
                    out.append({"event": name, "block": log["blockNumber"], "tx_hash": Web3.to_hex(log["transactionHash"]), **args})
            return sorted(out, key=lambda e: e["block"])
        except ChainDown:
            raise
        except Exception as exc:
            raise ChainDown(type(exc).__name__) from exc


# ------------------------------------------------------------------ database (non-sensitive app data)
SCHEMA = """
CREATE TABLE IF NOT EXISTS offers (code_hash TEXT PRIMARY KEY, credential TEXT, cred_hash TEXT, expires INTEGER);
CREATE TABLE IF NOT EXISTS issued (cred_hash TEXT PRIMARY KEY, label TEXT, holder TEXT, tx TEXT, issued_at INTEGER,
                                   status TEXT DEFAULT 'Active', revoke_tx TEXT);
CREATE TABLE IF NOT EXISTS requests (id TEXT PRIMARY KEY, verifier TEXT, claims TEXT, nonce TEXT, expires INTEGER, used INTEGER);
CREATE TABLE IF NOT EXISTS audit (ts INTEGER, event TEXT, hash_prefix TEXT, result TEXT, reason TEXT);
"""


def db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE_PATH"], timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.executescript(SCHEMA)
    return g.db


def audit(event, result, cred_hash=None, reason=None):
    """Audit row: event, result, reason code and only a 10-character hash prefix. Never personal data."""
    prefix = cred_hash[:10] if cred_hash else None
    db().execute("INSERT INTO audit VALUES (?, ?, ?, ?, ?)", (int(time.time()), event, prefix, result, reason))
    db().commit()
    current_app.logger.info("audit %s %s %s %s", event, result, reason, prefix)


# ------------------------------------------------------------------ verification
MESSAGES = {
    "OK": "All checks passed. Access granted.",
    "MALFORMED": "The submission is not valid JSON or is too large.",
    "MISSING_CREDENTIAL": "No credential was included in the presentation.",
    "SCHEMA_INVALID": "The credential or presentation is missing required fields or has fields in the wrong format.",
    "EXPIRED": "This credential has expired.",
    "NOT_YET_VALID": "This credential is not valid yet; its start date is in the future.",
    "BAD_SIGNATURE": "The issuer's signature does not match the credential. It may have been changed after it was signed.",
    "UNTRUSTED_ISSUER": "The organisation that signed this credential is not on the trusted issuer list.",
    "NOT_ANCHORED": "This credential was never recorded on the blockchain by its issuer.",
    "REVOKED": "The issuer has revoked this credential.",
    "HOLDER_MISMATCH": "The person presenting this credential is not the person it was issued to.",
    "HOLDER_PROOF_INVALID": "The holder's proof is missing or invalid.",
    "REQUEST_UNKNOWN": "This verification request does not exist.",
    "REQUEST_EXPIRED": "This verification request has expired. Please start a new one.",
    "REQUEST_REPLAYED": "This verification request has already been used. A presentation can only be used once.",
    "CHAIN_UNAVAILABLE": "The blockchain could not be reached, so access is denied for safety.",
    "INTERNAL_ERROR": "Something went wrong while checking, so access is denied for safety.",
}
CHECKS = [("format", "Format (valid JSON)"), ("schema", "Required fields present"), ("validity", "Within validity dates"),
          ("signature", "Issuer signature genuine"), ("issuer_trusted", "Issuer trusted on-chain"),
          ("status", "Credential active on-chain"), ("holder", "Holder proof and one-time request")]


class Fail(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def need(condition, code="SCHEMA_INVALID"):
    if not condition:
        raise Fail(code)


def parse_time(value):
    return datetime.strptime(value, TIME_FMT).replace(tzinfo=timezone.utc)


def check_schema(c):
    try:
        need(isinstance(c, dict) and c["@context"][0] == "https://www.w3.org/ns/credentials/v2")
        need(UUID_RE.match(c["id"]) and {"VerifiableCredential", "StudentCredential"} <= set(c["type"]))
        address_of(c["issuer"])
        address_of(c["credentialSubject"]["id"])
        parse_time(c["validFrom"]), parse_time(c["validUntil"])
        need(all(isinstance(c["credentialSubject"].get(k), str) and c["credentialSubject"][k] for k in CLAIMS))
        need(c["proof"]["type"] == "EthereumEip191Signature" and SIG_RE.match(c["proof"]["proofValue"]))
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
        raise Fail("SCHEMA_INVALID") from exc


def verify(raw: bytes, chain: Chain, presentation: bool = True) -> dict:
    """Runs the checks in a fixed order and stops at the first failure. Fails closed on any error.
    presentation=False is the credential-only check (steps 1-6, never an access decision)."""
    steps = CHECKS if presentation else CHECKS[:6]
    status = {cid: "skipped" for cid, _ in steps}
    step, disclosed = "format", {}

    def passed(next_step):
        nonlocal step
        status[step], step = "pass", next_step

    try:
        try:
            data = json.loads(raw.decode("utf-8")) if raw and len(raw) <= 65536 else None
        except (UnicodeDecodeError, ValueError, RecursionError):
            data = None
        need(isinstance(data, dict), "MALFORMED")
        passed("schema")
        if presentation:
            need(data.get("verifiableCredential") not in (None, {}, [], ""), "MISSING_CREDENTIAL")
            need(data.get("type") == "StudentPresentation" and re.match(r"^req_[\w-]{8,40}$", str(data.get("requestId")))
                 and re.match(r"^0x[0-9a-f]{64}$", str(data.get("nonce"))))
            try:
                address_of(data.get("holder"))
            except ValueError as exc:
                raise Fail("SCHEMA_INVALID") from exc
            cred = data["verifiableCredential"]
        else:
            cred = data
        check_schema(cred)
        passed("validity")
        now = datetime.now(timezone.utc)
        need(now >= parse_time(cred["validFrom"]), "NOT_YET_VALID")
        need(now <= parse_time(cred["validUntil"]), "EXPIRED")
        passed("signature")
        h, issuer = credential_hash(cred), address_of(cred["issuer"])
        try:
            genuine = signer_of(h, cred["proof"]["proofValue"]) == issuer
        except Exception:
            genuine = False
        need(genuine, "BAD_SIGNATURE")
        passed("issuer_trusted")
        need(chain.read("isTrustedIssuer", issuer), "UNTRUSTED_ISSUER")
        passed("status")
        state, anchored_by, _, _ = chain.read("getCredentialStatus", Web3.to_bytes(hexstr=h))
        need(state != 0 and anchored_by == issuer, "NOT_ANCHORED")
        need(state != 2, "REVOKED")
        if presentation:
            passed("holder")
            req = db().execute("SELECT * FROM requests WHERE id = ?", (data["requestId"],)).fetchone()
            need(req is not None, "REQUEST_UNKNOWN")
            need(not req["used"], "REQUEST_REPLAYED")
            need(req["expires"] >= time.time(), "REQUEST_EXPIRED")
            need(data["nonce"] == req["nonce"], "HOLDER_PROOF_INVALID")
            subject = cred["credentialSubject"]["id"]
            need(data["holder"] == subject, "HOLDER_MISMATCH")
            proof = data.get("holderProof")
            signature = proof.get("signature") if isinstance(proof, dict) else None
            need(isinstance(signature, str) and SIG_RE.match(signature), "HOLDER_PROOF_INVALID")
            # Rebuild what the holder must have signed from trusted values only.
            try:
                holder_ok = signer_of(keccak_json(holder_payload(h, subject, req["nonce"], req["id"])), signature) == address_of(subject)
            except Exception as exc:
                raise Fail("HOLDER_PROOF_INVALID") from exc
            need(holder_ok, "HOLDER_MISMATCH")
            cur = db().execute("UPDATE requests SET used = ? WHERE id = ? AND used IS NULL", (int(time.time()), req["id"]))
            db().commit()
            need(cur.rowcount == 1, "REQUEST_REPLAYED")
            disclosed = {c: cred["credentialSubject"][c] for c in json.loads(req["claims"])}
        status[step], code = "pass", "OK"
    except Fail as f:
        code = f.code
    except ChainDown:
        code = "CHAIN_UNAVAILABLE"
    except Exception:
        code = "INTERNAL_ERROR"
    if code != "OK":
        status[step] = "fail"
    checks = [{"id": cid, "label": label, "status": status[cid]} for cid, label in steps]
    result = {"reason_code": code, "message": MESSAGES[code], "checks": checks}
    if presentation:
        result.update(access="granted" if code == "OK" else "denied", disclosed=disclosed)
    else:
        result.update(credential_valid=code == "OK", note="Credential check only - access needs a full presentation with holder proof.")
    return result


# ------------------------------------------------------------------ web app
def create_app(test_config: dict | None = None) -> Flask:
    load_dotenv(HERE / ".env")
    cfg = {
        "RPC_URL": os.environ.get("RPC_URL", "http://127.0.0.1:8545"),
        "ADMIN_PRIVATE_KEY": os.environ.get("ADMIN_PRIVATE_KEY", ""),
        "ISSUER_PRIVATE_KEY": os.environ.get("ISSUER_PRIVATE_KEY", ""),
        "ADMIN_API_TOKEN": os.environ.get("ADMIN_API_TOKEN", ""),
        "ISSUER_API_TOKEN": os.environ.get("ISSUER_API_TOKEN", ""),
        "DATABASE_PATH": str(HERE / "app.db"),
        "DEPLOYMENT_FILE": str(ROOT / "deployments" / "localhost.json"),
        "ABI_FILE": str(HERE / "contract_abi.json"),
        "ISSUER_NAME": "Demo University",
        **(test_config or {}),
    }
    missing = [k for k in ("ADMIN_PRIVATE_KEY", "ISSUER_PRIVATE_KEY", "ADMIN_API_TOKEN", "ISSUER_API_TOKEN") if not cfg[k]]
    if missing:
        raise RuntimeError("Missing settings: " + ", ".join(missing) + ". Run .\\run.ps1 (it creates backend/.env).")

    app = Flask(__name__)
    app.config.update(cfg, MAX_CONTENT_LENGTH=256 * 1024,
                      ADMIN_ADDRESS=Account.from_key(cfg["ADMIN_PRIVATE_KEY"]).address,
                      ISSUER_ADDRESS=Account.from_key(cfg["ISSUER_PRIVATE_KEY"]).address)
    chain = Chain(cfg["RPC_URL"], cfg["DEPLOYMENT_FILE"], cfg["ABI_FILE"])
    results: dict[str, dict] = {}  # latest decision per request (memory only)

    @app.teardown_appcontext
    def close_db(_exc):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    def err(code, message, http):
        resp = jsonify(error=code, message=message)
        resp.status_code = http
        return resp

    def chain_down():
        return err("CHAIN_UNAVAILABLE", "The blockchain could not be reached.", 503)

    def body():
        try:
            data = json.loads(request.get_data(cache=False) or b"null")
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    def token(kind):  # kind = "Admin" or "Issuer": header X-<kind>-Token must match (constant-time compare)
        def deco(view):
            @wraps(view)
            def wrapped(*a, **k):
                got = request.headers.get(f"X-{kind}-Token", "").encode()
                if not hmac.compare_digest(got, app.config[f"{kind.upper()}_API_TOKEN"].encode()):
                    return err("UNAUTHORIZED", f"Missing or wrong X-{kind}-Token header.", 401)
                return view(*a, **k)
            return wrapped
        return deco

    def transact(event, send, known, cred_hash=None):
        """Sends a contract transaction; maps contract errors to API errors. Returns (tx_hash, None) or (None, response)."""
        try:
            tx = send()
        except Revert as exc:
            audit(event, "FAILED", cred_hash, str(exc))
            code, message, http = known.get(str(exc), ("REJECTED", "The contract rejected the request.", 409))
            return None, err(code, message, http)
        except ChainDown:
            return None, chain_down()
        audit(event, "OK", cred_hash)
        return tx, None

    @app.after_request
    def security_headers(resp):
        resp.headers.update({"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff",
                             "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})
        return resp

    @app.errorhandler(Exception)
    def any_error(e):  # JSON answers only, never a stack trace
        if isinstance(e, HTTPException):
            return err("MALFORMED" if e.code == 413 else e.name.upper().replace(" ", "_"), e.description, e.code)
        app.logger.error("unhandled %s on %s", type(e).__name__, request.path)
        return err("INTERNAL_ERROR", "Something went wrong.", 500)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/health")
    def health():
        try:
            c, dep = chain.contract()
            if chain.w3.eth.chain_id != 31337 or chain.w3.eth.get_code(c.address) in (b"", None):
                raise ChainDown("no contract")
            block = chain.w3.eth.block_number
        except Exception:
            return chain_down()
        return jsonify(ok=True, chain_id=31337, contract=dep["address"], block=block, admin_address=app.config["ADMIN_ADDRESS"],
                       issuer_address=app.config["ISSUER_ADDRESS"], issuer_name=app.config["ISSUER_NAME"])

    # ---- admin: trusted issuers
    @app.get("/api/admin/issuers")
    @token("Admin")
    def list_issuers():
        try:
            regs = [e for e in chain.events() if e["event"] == "IssuerRegistered"]
            issuers = [{"address": e["issuer"], "name": e["name"], "active": chain.read("isTrustedIssuer", e["issuer"])} for e in regs]
        except ChainDown:
            return chain_down()
        return jsonify(issuers=issuers)

    @app.post("/api/admin/issuers")
    @token("Admin")
    def register_issuer():
        b = body()
        address, name = b.get("address"), str(b.get("name", "")).strip()
        if not (isinstance(address, str) and Web3.is_address(address)):
            return err("INVALID_INPUT", "address must be 0x followed by 40 hex characters (not the token).", 400)
        if not TEXT_RE.match(name) or len(name) > 64:
            return err("INVALID_INPUT", "name must be 1-64 plain characters.", 400)
        address = Web3.to_checksum_address(address)
        tx, fail = transact("REGISTER_ISSUER", lambda: chain.send(app.config["ADMIN_PRIVATE_KEY"], "registerIssuer", address, name),
                            {"IssuerAlreadyRegistered": ("ALREADY_REGISTERED", "This address is already registered.", 409),
                             "OwnableUnauthorizedAccount": ("NOT_OWNER", "The admin key does not own the contract.", 403)})
        return fail or jsonify(address=address, name=name, tx_hash=tx)

    @app.post("/api/admin/issuers/<address>/deactivate")
    @token("Admin")
    def deactivate_issuer(address):
        if not Web3.is_address(address):
            return err("INVALID_INPUT", "address must be an Ethereum address.", 400)
        address = Web3.to_checksum_address(address)
        tx, fail = transact("DEACTIVATE_ISSUER", lambda: chain.send(app.config["ADMIN_PRIVATE_KEY"], "deactivateIssuer", address),
                            {"IssuerNotActive": ("NOT_ACTIVE", "This issuer is not registered or already inactive.", 409)})
        return fail or jsonify(address=address, tx_hash=tx)

    # ---- issuer: sign, anchor, offer, revoke
    @app.post("/api/issuer/credentials")
    @token("Issuer")
    def issue():
        b = body()
        holder, label, student_id = b.get("holder_did"), str(b.get("label", "")).strip(), str(b.get("student_id", "")).strip()
        programme, status, days = str(b.get("programme", "")).strip(), b.get("enrollment_status"), b.get("valid_days", 365)
        if not (isinstance(holder, str) and DID_RE.match(holder)):
            return err("INVALID_INPUT", "holder_did must look like did:ethr:0x7a69:0x<40 hex>.", 400)
        if not (TEXT_RE.match(label) and len(label) <= 60 and TEXT_RE.match(programme) and STUDENT_ID_RE.match(student_id)
                and status in ENROLLMENT and isinstance(days, int) and not isinstance(days, bool) and 1 <= days <= 1825):
            return err("INVALID_INPUT", "Check the fields: label, programme, student ID like DEMO-0001 (synthetic), "
                       "status, and valid days 1-1825.", 400)
        try:
            if not chain.read("isTrustedIssuer", app.config["ISSUER_ADDRESS"]):
                return err("ISSUER_NOT_TRUSTED", "This issuer is not on the trusted list. Ask the admin to register it.", 403)
        except ChainDown:
            return chain_down()
        cred = make_credential(app.config["ISSUER_PRIVATE_KEY"], holder, student_id, app.config["ISSUER_NAME"], programme, status, days)
        h = cred["proof"]["credentialHash"]
        tx, fail = transact("ISSUE", lambda: chain.send(app.config["ISSUER_PRIVATE_KEY"], "issueCredential", Web3.to_bytes(hexstr=h)), {}, h)
        if fail:
            return fail
        raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(12))
        code, expires = f"{raw[:4]}-{raw[4:8]}-{raw[8:]}", int(time.time()) + 15 * 60
        db().execute("INSERT INTO issued (cred_hash, label, holder, tx, issued_at) VALUES (?, ?, ?, ?, ?)", (h, label, holder, tx, int(time.time())))
        db().execute("INSERT INTO offers VALUES (?, ?, ?, ?)", (hashlib.sha256(code.encode()).hexdigest(), json.dumps(cred), h, expires))
        db().commit()
        return jsonify(claim_code=code, credential_hash=h, tx_hash=tx, expires_at=expires)

    @app.get("/api/issuer/credentials")
    @token("Issuer")
    def list_credentials():
        rows = db().execute("SELECT * FROM issued ORDER BY issued_at DESC").fetchall()
        return jsonify(credentials=[dict(r) for r in rows])

    @app.post("/api/issuer/credentials/<cred_hash>/revoke")
    @token("Issuer")
    def revoke(cred_hash):
        if not HASH_RE.match(cred_hash):
            return err("INVALID_INPUT", "credential hash must be 0x + 64 hex characters.", 400)
        h = cred_hash.lower()
        tx, fail = transact("REVOKE", lambda: chain.send(app.config["ISSUER_PRIVATE_KEY"], "revokeCredential", Web3.to_bytes(hexstr=h)),
                            {"CredentialNotActive": ("NOT_ACTIVE", "This credential is unknown or already revoked.", 409),
                             "NotCredentialIssuer": ("NOT_CREDENTIAL_ISSUER", "Only the issuer that anchored it can revoke it.", 403)}, h)
        if fail:
            return fail
        db().execute("UPDATE issued SET status = 'Revoked', revoke_tx = ? WHERE cred_hash = ?", (tx, h))
        db().commit()
        return jsonify(credential_hash=h, tx_hash=tx)

    # ---- wallet: redeem the one-time claim code (server copy is deleted)
    @app.post("/api/wallet/claim")
    def claim():
        code = str(body().get("claim_code", "")).strip().upper().replace(" ", "")
        key = hashlib.sha256(code.encode()).hexdigest()
        conn = db()
        conn.execute("BEGIN IMMEDIATE")  # select + delete atomically: a code works exactly once
        row = conn.execute("SELECT * FROM offers WHERE code_hash = ?", (key,)).fetchone()
        conn.execute("DELETE FROM offers WHERE code_hash = ?", (key,))
        conn.commit()
        if row is None:
            audit("CLAIM", "FAILED", reason="OFFER_NOT_FOUND")
            return err("OFFER_NOT_FOUND", "This claim code is not valid or has already been used.", 404)
        if row["expires"] < time.time():
            audit("CLAIM", "FAILED", row["cred_hash"], "OFFER_EXPIRED")
            return err("OFFER_EXPIRED", "This claim code has expired. Ask the issuer for a new one.", 410)
        audit("CLAIM", "OK", row["cred_hash"])
        return jsonify(credential=json.loads(row["credential"]))

    # ---- verifier: requests with one-time nonces, presentations, credential-only check
    @app.post("/api/verifier/requests")
    def create_request():
        b = body()
        name, claims = str(b.get("verifier_name", "")).strip(), b.get("requested_claims")
        if not TEXT_RE.match(name) or not isinstance(claims, list) or not claims or len(set(claims)) != len(claims) \
                or not all(c in CLAIMS for c in claims):
            return err("INVALID_INPUT", "Give a verifier name and a non-empty list of claims from: " + ", ".join(CLAIMS), 400)
        rid, nonce, expires = "req_" + secrets.token_urlsafe(12), "0x" + secrets.token_hex(32), int(time.time()) + 300
        db().execute("INSERT INTO requests VALUES (?, ?, ?, ?, ?, NULL)", (rid, name, json.dumps(claims), nonce, expires))
        db().commit()
        return jsonify(request_id=rid, verifier_name=name, requested_claims=claims, nonce=nonce, expires_at=expires)

    @app.get("/api/verifier/requests/<rid>")
    def get_request(rid):
        r = db().execute("SELECT * FROM requests WHERE id = ?", (rid,)).fetchone()
        if r is None:
            return err("REQUEST_UNKNOWN", MESSAGES["REQUEST_UNKNOWN"], 404)
        state = "used" if r["used"] else "expired" if r["expires"] < time.time() else "pending"
        return jsonify(request_id=rid, verifier_name=r["verifier"], requested_claims=json.loads(r["claims"]),
                       nonce=r["nonce"], expires_at=r["expires"], status=state)

    @app.get("/api/verifier/requests/<rid>/result")
    def get_result(rid):
        return jsonify(status="decided", result=results[rid]) if rid in results else jsonify(status="pending")

    @app.post("/api/verifier/presentations")
    def present():
        raw = request.get_data(cache=False)
        result = verify(raw, chain, presentation=True)
        try:
            data = json.loads(raw)
            rid, h = data.get("requestId"), credential_hash(data["verifiableCredential"])
        except Exception:
            rid, h = None, None
        audit("VERIFY", result["access"].upper(), h, result["reason_code"])
        if isinstance(rid, str) and db().execute("SELECT 1 FROM requests WHERE id = ?", (rid,)).fetchone():
            results[rid] = result
        return jsonify(result)

    @app.post("/api/verifier/check-credential")
    def check_credential():
        result = verify(request.get_data(cache=False), chain, presentation=False)
        audit("CHECK", "VALID" if result["credential_valid"] else "INVALID", None, result["reason_code"])
        return jsonify(result)

    @app.get("/api/activity")
    def activity():
        try:
            return jsonify(events=chain.events())
        except ChainDown:
            return chain_down()

    return app
