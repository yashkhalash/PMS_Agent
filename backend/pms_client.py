import io
from urllib.parse import urljoin, urlparse
from playwright.sync_api import sync_playwright
from pypdf import PdfReader
from backend.config import settings

# Nav links that don't lead to real content pages, or that mutate
# state / log the user out — never crawl these.
_SKIP_HREF_SUBSTRINGS = (
    "logout",
    "pms_policy/dashboard",  # "Clear" filter action, not a content page
)

class PMSClient:
    """
    Adapter for the internal PMS portal.

    IMPORTANT:
    Do not hard-code credentials. Put them in .env.
    The selectors below are intentionally configurable because internal
    portals can change their HTML.

    PMS_POLICY_URL is now treated as the PMS base/entry URL (e.g.
    https://pms1.nyusoft.in). After login, we discover the top-nav links
    (Dashboard, Projects, Report, Leaves, Desktime, Overtime, Misc Work,
    Policy, ...) and index each page's visible text. Any page that itself
    links out to PDFs (like the Policy page) has those PDFs downloaded
    and text-extracted too, since PMS card text alone often has no real
    content.
    """

    def fetch_policy_pages(self):
        if not settings.PMS_USERNAME or not settings.PMS_PASSWORD:
            raise RuntimeError("Set PMS_USERNAME and PMS_PASSWORD in .env")

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(settings.PMS_POLICY_URL, wait_until="networkidle")

            self._login(page)

            page.goto(settings.PMS_POLICY_URL, wait_until="networkidle")
            page.wait_for_load_state("domcontentloaded")

            if "login" in page.url.lower():
                browser.close()
                raise RuntimeError(
                    "Login failed: still on the login page after submitting "
                    "credentials. Check PMS_USERNAME/PMS_PASSWORD in .env."
                )

            nav_links = self._discover_nav_links(page)

            docs = []
            for title, url in nav_links:
                try:
                    docs.extend(self._crawl_page(page, title, url))
                except Exception as e:
                    # One broken/slow nav page shouldn't kill the whole sync.
                    print(f"[PMSClient] skipping {title} ({url}): {e}")

            browser.close()

        if not docs:
            raise RuntimeError(
                "Logged in successfully, but no content could be read "
                "from the PMS nav pages."
            )

        return docs

    def _discover_nav_links(self, page):
        base = settings.PMS_POLICY_URL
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

            full_url = urljoin(base, href)
            if urlparse(full_url).netloc != domain:
                continue
            if full_url in seen_urls:
                continue

            seen_urls.add(full_url)
            links.append((text, full_url))

        return links

    def _crawl_page(self, page, title, url):
        page.goto(url, wait_until="networkidle")
        page.wait_for_load_state("domcontentloaded")

        page_title = page.title() or title
        body_text = page.locator("body").inner_text().strip()

        docs = []
        if body_text:
            docs.append({
                "title": page_title,
                "url": url,
                "text": body_text,
            })

        # Edit Profile shows field labels in plain text but the actual
        # values live in <input>/<select> value attributes, invisible to
        # innerText(). Pull those out explicitly.
        if "edit-profile" in url:
            profile_text = self._extract_profile_fields(page)
            if profile_text:
                docs.append({
                    "title": f"{page_title} - Profile Details",
                    "url": url,
                    "text": profile_text,
                })

        # The leave balance (EL/SL/CL remaining) only renders inside the
        # "Apply Leave" modal, not on the dashboard page itself.
        if "pms_leave/dashboard" in url:
            balance_text = self._extract_leave_balance(page)
            if balance_text:
                docs.append({
                    "title": f"{page_title} - Leave Balance",
                    "url": url,
                    "text": balance_text,
                })

        # Pages like Policy are just cards linking out to PDFs with the
        # real content — pull those in too.
        pdf_cards = page.locator(".my_column")
        card_count = pdf_cards.count()
        for i in range(card_count):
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
        # Read label text + the actual filled-in input/select value,
        # skipping password fields and the file upload control.
        fields = page.evaluate("""
            () => {
                const out = [];
                document.querySelectorAll('input, select, textarea').forEach(el => {
                    if (el.type === 'password' || el.type === 'file' || el.type === 'hidden') return;
                    const label = el.closest('div')?.querySelector('label')?.innerText?.trim()
                        || el.getAttribute('placeholder')
                        || el.name;
                    let value = el.tagName === 'SELECT'
                        ? el.options[el.selectedIndex]?.text
                        : el.value;
                    if (label && value) out.push(`${label}: ${value}`);
                });
                return out;
            }
        """)
        return "\n".join(fields).strip()

    def _extract_leave_balance(self, page):
        apply_button = page.get_by_text("Apply", exact=False).first
        if apply_button.count() == 0:
            return ""
        try:
            apply_button.click()
            page.wait_for_timeout(1000)
            text = page.locator("body").inner_text()
        except Exception:
            return ""
        finally:
            # Close the modal without submitting anything.
            page.keyboard.press("Escape")
            page.wait_for_timeout(300)

        if "Available Leaves" not in text:
            return ""
        # Keep just the relevant snippet, not the whole modal boilerplate.
        idx = text.index("Available Leaves")
        return text[idx:idx + 200].strip()

    def _extract_pdf_text(self, page, url):
        # Use the authenticated browser context to fetch the PDF bytes so
        # session cookies are sent, then extract text locally.
        response = page.context.request.get(url)
        if not response.ok:
            return ""
        pdf_bytes = response.body()
        reader = PdfReader(io.BytesIO(pdf_bytes))
        text = "\n".join(page_.extract_text() or "" for page_ in reader.pages)
        return text.strip()

    def _login(self, page):
        username = page.locator(
            'input[name="username"], input[placeholder*="user" i], input[type="text"]'
        ).first
        password = page.locator(
            'input[name="password"], input[placeholder*="password" i], input[type="password"]'
        ).first

        username.fill(settings.PMS_USERNAME)
        password.fill(settings.PMS_PASSWORD)

        button = page.get_by_role("button", name="Login")
        if button.count():
            button.first.click()
        else:
            page.locator('button[type="submit"], input[type="submit"]').first.click()

        page.wait_for_load_state("networkidle")
