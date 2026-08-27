import io
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

from backend.config import load_settings

_SKIP_HREF_SUBSTRINGS = (
    "logout",
    "pms_policy/dashboard",
)

_PROFILE_HREF = re.compile(r"edit[-_]?profile", re.I)
_PROFILE_TEXT = re.compile(r"edit\s*profile|my\s*profile", re.I)

# NEVER use wait_until="networkidle" — PMS keeps long-polling open.
_NAV_WAIT = "commit"
_POST_NAV_MS = 1200
_CHROMIUM_READY = False

_LAUNCH_ARGS = [
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu",
    "--disable-software-rasterizer",
    "--single-process",
]


def _ensure_playwright_browsers_path() -> None:
    # Prefer home cache; fall back to /tmp on restricted hosts.
    candidates = [
        Path.home() / ".cache" / "ms-playwright",
        Path("/tmp") / "ms-playwright",
    ]
    current = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "")
    if current and "cursor-sandbox-cache" not in current:
        path = Path(current)
        try:
            path.mkdir(parents=True, exist_ok=True)
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(path)
            return
        except OSError:
            pass

    for preferred in candidates:
        try:
            preferred.mkdir(parents=True, exist_ok=True)
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(preferred)
            return
        except OSError:
            continue


def ensure_chromium_installed() -> None:
    """Install Chromium for the installed Playwright version (Streamlit Cloud)."""
    global _CHROMIUM_READY
    if _CHROMIUM_READY:
        return

    _ensure_playwright_browsers_path()
    cmd = [sys.executable, "-m", "playwright", "install", "chromium"]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=600,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "Failed to install Playwright Chromium.\n"
            f"{(result.stderr or result.stdout or '')[:1000]}"
        )
    _CHROMIUM_READY = True


def _launch_browser(playwright):
    global _CHROMIUM_READY
    ensure_chromium_installed()
    try:
        return playwright.chromium.launch(headless=True, args=_LAUNCH_ARGS)
    except Exception as first_err:
        # Re-download matching browser build once, then retry.
        _CHROMIUM_READY = False
        ensure_chromium_installed()
        try:
            return playwright.chromium.launch(headless=True, args=_LAUNCH_ARGS)
        except Exception as second_err:
            raise RuntimeError(
                "Playwright Chromium could not start on this host.\n"
                "Redeploy after packages.txt is on the repo root.\n"
                f"Original error: {second_err}"
            ) from second_err


def _new_page(browser):
    context = browser.new_context(ignore_https_errors=True)
    context.set_default_timeout(20_000)
    context.set_default_navigation_timeout(45_000)
    page = context.new_page()
    return context, page


def _goto(page, url: str):
    page.goto(url, wait_until=_NAV_WAIT, timeout=45_000)
    try:
        page.wait_for_load_state("domcontentloaded", timeout=15_000)
    except Exception:
        pass
    page.wait_for_timeout(_POST_NAV_MS)


class PMSClient:
    """PMS portal adapter. Credentials come only from the login form."""

    def __init__(self, username: str, password: str, base_url: str | None = None):
        self.username = (username or "").strip()
        self.password = password or ""
        self.base_url = (base_url or load_settings().PMS_POLICY_URL).rstrip("/")

    def login_and_load_employee(self) -> dict:
        if not self.username or not self.password:
            raise RuntimeError("User name and password are required.")

        context = None
        with sync_playwright() as p:
            browser = _launch_browser(p)
            try:
                context, page = _new_page(browser)
                self._login(page)

                if self._still_on_login(page):
                    hint = self._login_error_text(page)
                    raise RuntimeError(
                        hint
                        or f"Login failed for '{self.username}'. "
                        "Check user name and password."
                    )

                display_name = self._extract_display_name(page) or self.username
                fields = {}
                photo_bytes = None
                profile_url = urljoin(self.base_url + "/", "edit-profile")
                leave_balance = ""

                try:
                    _goto(page, profile_url)
                    if not self._still_on_login(page):
                        fields = self._extract_profile_fields_dict(page)
                        photo_bytes = self._extract_profile_photo(page)
                        display_name = (
                            fields.get("Full Name")
                            or fields.get("Name")
                            or fields.get("Employee Name")
                            or display_name
                        )
                except Exception as exc:
                    print(f"[PMSClient] profile load skipped for {self.username}: {exc}")

                try:
                    leave_url = urljoin(self.base_url + "/", "pms_leave/dashboard")
                    _goto(page, leave_url)
                    if not self._still_on_login(page):
                        leave_balance = self._extract_leave_balance(page)
                except Exception as exc:
                    print(f"[PMSClient] leave balance skipped for {self.username}: {exc}")

                return {
                    "fields": fields,
                    "display_name": display_name,
                    "photo_bytes": photo_bytes,
                    "leave_balance": leave_balance,
                    "profile_url": profile_url,
                    "username": self.username,
                }
            finally:
                if context is not None:
                    try:
                        context.close()
                    except Exception:
                        pass
                browser.close()

    def fetch_policy_pages(self):
        if not self.username or not self.password:
            raise RuntimeError("Sign in first so PMS credentials are available.")

        context = None
        docs = []
        with sync_playwright() as p:
            browser = _launch_browser(p)
            try:
                context, page = _new_page(browser)
                self._login(page)

                if self._still_on_login(page):
                    raise RuntimeError(
                        self._login_error_text(page)
                        or f"Login failed for '{self.username}'."
                    )

                _goto(page, self.base_url)
                nav_links = self._discover_nav_links(page)

                for title, url in nav_links:
                    try:
                        docs.extend(self._crawl_page(page, title, url))
                    except Exception as e:
                        print(f"[PMSClient] skipping {title} ({url}): {e}")
            finally:
                if context is not None:
                    try:
                        context.close()
                    except Exception:
                        pass
                browser.close()

        if not docs:
            raise RuntimeError(
                "Logged in successfully, but no content could be read "
                "from the PMS nav pages."
            )
        return docs

    def _discover_nav_links(self, page):
        base = self.base_url
        domain = urlparse(base).netloc
        anchors = page.locator("a[href]")
        count = anchors.count()
        seen_urls = set()
        links = []
        for i in range(count):
            a = anchors.nth(i)
            href = a.get_attribute("href")
            text = a.inner_text().strip()
            if not href or not text:
                continue
            if href.startswith("javascript:") or href.startswith("#"):
                continue
            if any(s in href for s in _SKIP_HREF_SUBSTRINGS):
                continue
            full_url = urljoin(base + "/", href)
            if urlparse(full_url).netloc != domain:
                continue
            if full_url in seen_urls:
                continue
            seen_urls.add(full_url)
            links.append((text, full_url))
        return links

    def _still_on_login(self, page) -> bool:
        try:
            path = urlparse(page.url or "").path.lower().rstrip("/")
        except Exception:
            path = (page.url or "").lower()
        return path.endswith("/login") or path == "login"

    def _login_error_text(self, page) -> str:
        try:
            text = page.evaluate("""
                () => {
                    const sels = [
                        '.alert-danger', '.alert', '.error', '.invalid-feedback',
                        '.toast-message', '.swal2-html-container', '.text-danger',
                        '.help-block', '.flash-message'
                    ];
                    for (const s of sels) {
                        const el = document.querySelector(s);
                        const t = el && el.innerText && el.innerText.trim();
                        if (t) return t.slice(0, 240);
                    }
                    return '';
                }
            """) or ""
            return " ".join(str(text).split())
        except Exception:
            return ""

    def _extract_display_name(self, page):
        try:
            return page.evaluate("""
                () => {
                    const sels = [
                        '.user-name', '.profile-name', '.navbar .dropdown-toggle',
                        '.user-info', '.employee-name', '.topbar .username'
                    ];
                    for (const s of sels) {
                        const el = document.querySelector(s);
                        const t = el && el.innerText && el.innerText.trim();
                        if (t && t.length < 80) return t;
                    }
                    return '';
                }
            """) or ""
        except Exception:
            return ""

    def _crawl_page(self, page, title, url):
        _goto(page, url)
        page_title = page.title() or title
        body_text = page.locator("body").inner_text().strip()
        docs = []
        if body_text:
            docs.append({"title": page_title, "url": url, "text": body_text})

        if "edit-profile" in url or "edit_profile" in url:
            profile_text = self._extract_profile_fields(page)
            if profile_text:
                docs.append({
                    "title": f"{page_title} - Profile Details",
                    "url": url,
                    "text": profile_text,
                })

        if "pms_leave/dashboard" in url:
            balance_text = self._extract_leave_balance(page)
            if balance_text:
                docs.append({
                    "title": f"{page_title} - Leave Balance",
                    "url": url,
                    "text": balance_text,
                })

        pdf_cards = page.locator(".my_column")
        for i in range(pdf_cards.count()):
            card = pdf_cards.nth(i)
            title_locator = card.locator(".my_card p").first
            link_locator = card.locator("a[href]").first
            if title_locator.count() == 0 or link_locator.count() == 0:
                continue
            card_title = title_locator.inner_text().strip()
            href = link_locator.get_attribute("href")
            if not href:
                continue
            pdf_url = urljoin(url, href)
            text = self._extract_pdf_text(page, pdf_url)
            if text:
                docs.append({
                    "title": f"{page_title} - {card_title}",
                    "url": pdf_url,
                    "text": text,
                })
        return docs

    def _extract_profile_fields(self, page):
        fields = self._extract_profile_fields_dict(page)
        return "\n".join(f"{k}: {v}" for k, v in fields.items()).strip()

    def _extract_profile_fields_dict(self, page):
        fields = page.evaluate("""
            () => {
                const out = {};
                const push = (label, value) => {
                    if (!label || value === undefined || value === null) return;
                    const l = String(label).replace(/\\s+/g, ' ').replace(/[:*]+$/, '').trim();
                    const v = String(value).trim();
                    if (l && v && !out[l]) out[l] = v;
                };
                document.querySelectorAll('input, select, textarea').forEach(el => {
                    if (el.type === 'password' || el.type === 'file' || el.type === 'hidden') return;
                    const label = el.closest('.form-group, .mb-3, div')?.querySelector('label')?.innerText
                        || el.getAttribute('placeholder')
                        || el.name;
                    let value = el.tagName === 'SELECT'
                        ? el.options[el.selectedIndex]?.text
                        : el.value;
                    push(label, value);
                });
                document.querySelectorAll('table tr').forEach(tr => {
                    const cells = tr.querySelectorAll('th, td');
                    if (cells.length >= 2) push(cells[0].innerText, cells[1].innerText);
                });
                document.querySelectorAll('dt').forEach(dt => {
                    const dd = dt.nextElementSibling;
                    if (dd && dd.tagName === 'DD') push(dt.innerText, dd.innerText);
                });
                return out;
            }
        """)
        return fields or {}

    def _extract_profile_photo(self, page):
        try:
            src = page.evaluate("""
                () => {
                    const imgs = [...document.querySelectorAll('img')];
                    const hit = imgs.find(img => {
                        const s = (img.src || '').toLowerCase();
                        const c = (img.className || '').toLowerCase();
                        return s.includes('upload') || s.includes('profile')
                            || s.includes('avatar') || c.includes('profile')
                            || c.includes('avatar') || c.includes('user');
                    });
                    return hit ? hit.src : '';
                }
            """)
            if not src:
                return None
            response = page.context.request.get(src)
            if not response.ok:
                return None
            body = response.body()
            if body and len(body) < 2_000_000:
                return body
        except Exception:
            return None
        return None

    def _extract_leave_balance(self, page):
        apply_button = page.get_by_text("Apply", exact=False).first
        if apply_button.count() == 0:
            return ""
        text = ""
        try:
            apply_button.click(no_wait_after=True, timeout=5_000)
            page.wait_for_timeout(1000)
            text = page.locator("body").inner_text()
        except Exception:
            return ""
        finally:
            try:
                page.keyboard.press("Escape")
                page.wait_for_timeout(300)
            except Exception:
                pass
        if "Available Leaves" not in text:
            return ""
        idx = text.index("Available Leaves")
        return text[idx:idx + 200].strip()

    def _extract_pdf_text(self, page, url):
        response = page.context.request.get(url)
        if not response.ok:
            return ""
        pdf_bytes = response.body()
        reader = PdfReader(io.BytesIO(pdf_bytes))
        text = "\n".join(page_.extract_text() or "" for page_ in reader.pages)
        return text.strip()

    def _login(self, page):
        login_url = urljoin(self.base_url + "/", "login")
        _goto(page, login_url)

        username = page.locator("#username")
        password = page.locator("#password")
        username.wait_for(state="visible", timeout=20_000)

        username.fill("")
        password.fill("")
        username.fill(self.username)
        password.fill(self.password)

        if username.input_value().strip() != self.username:
            username.fill(self.username)
        if not password.input_value():
            password.fill(self.password)

        page.locator('button[type="submit"]').first.click(no_wait_after=True)

        stepped = 0
        while stepped < 25_000:
            page.wait_for_timeout(500)
            stepped += 500
            if not self._still_on_login(page):
                page.wait_for_timeout(800)
                return
            if self._login_error_text(page):
                return
