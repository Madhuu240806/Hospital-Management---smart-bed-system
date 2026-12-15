"""Tiny client for talking to the FastAPI backend."""
import os

import requests

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000").rstrip("/")


class ApiError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _detail(response: requests.Response) -> str:
    try:
        detail = response.json().get("detail", response.text)
    except Exception:
        return response.text or f"Error {response.status_code}"
    if isinstance(detail, list):  # validation errors from FastAPI
        return "; ".join(f"{'.'.join(str(x) for x in d.get('loc', [])[1:])}: {d.get('msg')}" for d in detail)
    return str(detail)


def call(method: str, path: str, token: str | None = None, **kwargs):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        response = requests.request(method, API_URL + path, headers=headers, timeout=20, **kwargs)
    except requests.RequestException:
        raise ApiError(0, "Cannot reach the server. Is the API running?")
    if response.status_code >= 400:
        raise ApiError(response.status_code, _detail(response))
    return response.json()


def login(username: str, password: str) -> dict:
    return call("POST", "/auth/login", data={"username": username, "password": password})
