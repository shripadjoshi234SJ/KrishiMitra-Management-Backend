"""End-to-end backend flow probe: register -> login -> owner dashboard -> core
module endpoints -> cleanup.

Reads credentials only from backend/.env (never prints them) and removes the
probe user and its audit logs from MongoDB when finished. Run from backend/:

    python tools/verify_flow.py
"""
import os
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import MONGODB_URI, MONGODB_DB  # noqa: E402 - sanitized loader

BASE_URL = os.getenv("PROBE_BASE_URL", "http://127.0.0.1:8000")

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

probe_email = f"flowprobe+{int(time.time())}@example.com"
probe_mobile = "9" + str(int(time.time()))[-9:]
password = "Probe#12345"


def cleanup_atlas():
    client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=8000, uuidRepresentation="standard")
    db = client[MONGODB_DB]
    user = db.users.find_one({"email": probe_email})
    if user:
        db.users.delete_one({"_id": user["_id"]})
        db.audit_logs.delete_many({"user_id": user["_id"]})
        client.close()
        return True
    client.close()
    return False


def main() -> int:
    failures = []
    token = None

    with httpx.Client(timeout=30) as client:
        register = client.post(
            f"{BASE_URL}/api/auth/register",
            json={
                "full_name": "Flow Probe",
                "mobile": probe_mobile,
                "email": probe_email,
                "password": password,
                "role": "owner",
                "shop": {"name": "Probe Kendra", "address": "probe", "city": "Probe", "state": "Probe"},
                "terms": True,
            },
        )
        if register.status_code != 201:
            failures.append(f"register -> {register.status_code}: {register.text[:200]}")
            print("REGISTER: FAIL")
        else:
            body = register.json()
            token = body.get("access_token")
            ok = bool(token) and body.get("user", {}).get("role") == "owner"
            print("REGISTER:", "OK (token issued, role=owner)" if ok else "FAIL (bad response shape)")
            if not ok:
                failures.append("register response missing token/role")

        headers = {"Authorization": f"Bearer {token}"} if token else {}

        me = client.get(f"{BASE_URL}/api/auth/me", headers=headers)
        print("AUTH/ME:", "OK" if me.status_code == 200 else f"FAIL ({me.status_code})")
        if me.status_code != 200:
            failures.append(f"/api/auth/me -> {me.status_code}")

        login = client.post(
            f"{BASE_URL}/api/auth/login",
            json={"identifier": probe_email, "password": password},
        )
        if login.status_code != 200:
            print("LOGIN:", f"FAIL ({login.status_code})")
            failures.append(f"login -> {login.status_code}")
        else:
            token = login.json().get("access_token")
            headers = {"Authorization": f"Bearer {token}"} if token else {}
            print("LOGIN:", "OK (token issued)")

        module_checks = {
            "OWNER DASHBOARD": "/api/dashboard/owner",
            "PRODUCTS": "/api/products",
            "PRODUCT CATEGORIES": "/api/products/categories/list",
            "INVENTORY": "/api/inventory",
            "EXPENSE CATEGORIES": "/api/expenses/categories",
            "EXPENSE SUMMARY": "/api/expenses/summary",
            "SUPPLIERS": "/api/suppliers",
            "CUSTOMERS": "/api/customers",
            "SALES REPORT": "/api/reports/sales",
            "PROFIT REPORT": "/api/reports/profit",
            "INVENTORY REPORT": "/api/reports/inventory",
            "AUDIT LOGS": "/api/audit-logs",
            "USERS": "/api/users",
            "ASSISTANT": "/api/assistant/chat",
        }
        for label, path in module_checks.items():
            try:
                if path.endswith("/chat"):
                    response = client.post(f"{BASE_URL}{path}", json={"message": "what is my net profit"}, headers=headers)
                else:
                    response = client.get(f"{BASE_URL}{path}", headers=headers)
                ok = response.status_code == 200
            except Exception as exc:  # pragma: no cover
                print(label, "FAIL (exception)", exc)
                failures.append(f"{path} raised {exc}")
                continue
            print(f"{label}:", "OK" if ok else f"FAIL ({response.status_code})")
            if not ok:
                failures.append(f"{path} -> {response.status_code}")

        unauth = client.get(f"{BASE_URL}/api/products")
        print("ROLE SECURITY (products without token):", "OK (401)" if unauth.status_code == 401 else f"UNEXPECTED ({unauth.status_code})")
        if unauth.status_code != 401:
            failures.append(f"unauthenticated /api/products -> {unauth.status_code}")

        api_unknown = client.get(f"{BASE_URL}/api/definitely-not-a-route")
        spa_leak = "text/html" in api_unknown.headers.get("content-type", "")
        print("API 404 ISOLATION:", "OK (JSON, no HTML fallback)" if api_unknown.status_code == 404 and not spa_leak else "FAIL")
        if api_unknown.status_code != 404 or spa_leak:
            failures.append(f"unknown /api path -> {api_unknown.status_code}, html={spa_leak}")

    removed = cleanup_atlas()
    print("PROBE CLEANUP:", "OK (probe user removed from Atlas)" if removed else "nothing to remove")

    if failures:
        print("RESULT: FAILURES ->", "; ".join(failures))
        return 1
    print("RESULT: PASS (register, login, dashboard and all module endpoints verified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
