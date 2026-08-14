import re
import json
import requests
import subprocess
from urllib.parse import urlparse
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 11; Mobile) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Referer": "https://google.com"
}

def is_eporner_url(url):
    try:
        domain = urlparse(url).netloc.lower()
        if domain.startswith("www."):
            domain = domain[4:]
        return "eporner" in domain
    except:
        return False

def get_session():
    session = requests.Session()
    session.headers.update(HEADERS)

    retries = Retry(
        total=5,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"]
    )

    adapter = HTTPAdapter(max_retries=retries)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session

def clean_url(link):
    return (
        link.replace("\\/", "/")
        .replace("\\u002F", "/")
        .replace("&amp;", "&")
        .replace("\\", "")
    )

def extract_eporner(url, session):
    data = {"title": "Unknown", "thumbnail": None, "qualities": {}}

    r = session.get(url, timeout=30)
    r.raise_for_status()
    html = r.text

    m_title = re.search(r'(?<=<title>).*?(?=</title>)', html, re.I | re.S)
    if m_title:
        data["title"] = m_title.group(0).strip()

    m_thumb = re.search(r'https://static[^"\']+\.jpg', html)
    if m_thumb:
        data["thumbnail"] = clean_url(m_thumb.group(0))

    for link in re.findall(
        r'https://[^"\']+[0-9]{3,4}p[^"\']+\.mp4[^"\']*',
        html
    ):
        link = clean_url(link)
        q = re.search(r'([0-9]{3,4}p)', link)

        if q:
            data["qualities"][q.group(1)] = link

    if not data["qualities"]:
        try:
            json_data = subprocess.check_output(
                ["yt-dlp", "-J", "--no-playlist", url],
                stderr=subprocess.DEVNULL
            )

            formats = json.loads(json_data).get("formats", [])

            for f in formats:
                v_url = f.get("url")
                height = f.get("height")

                if v_url and height:
                    data["qualities"][f"{height}p"] = v_url

        except:
            pass

    return data

def extract_with_retry(url, session, max_attempts=3):
    """
    Try extraction maximum 3 times.
    If qualities are found, stop immediately.
    """
    last_data = None

    for attempt in range(1, max_attempts + 1):
        try:
            print(f"\nAttempt {attempt}/{max_attempts}...")
            data = extract_eporner(url, session)
            last_data = data

            # Link mil gaya, retry ki zarurat nahi
            if data["qualities"]:
                print("✓ Link found")
                return data
            print("❌ No quality link found")
        except Exception as e:
            print(f"❌ Attempt {attempt} failed: {e}")

    return last_data or {
        "title": "Unknown",
        "thumbnail": None,
        "qualities": {}
    }

def get_all_qualities(qualities):
    """
    Return all available qualities sorted from lowest to highest.
    """
    parsed = []

    for q, link in qualities.items():
        m = re.search(r'(\d+)p', q)
        if m and link:
            parsed.append((int(m.group(1)), link))

    # Remove duplicate qualities
    unique = {}
    for num, link in parsed:
        unique[num] = link

    return sorted(unique.items())


# --- NETLIFY API HANDLER (CLI ki jagah ye use hoga) ---
def handler(event, context):
    try:
        # URL ko query parameters se nikalna (e.g., ?url=https://...)
        query_params = event.get("queryStringParameters", {})
        url = query_params.get("url")

        if not url:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "Please provide a 'url' parameter. Example: ?url=YOUR_LINK"})
            }

        if not is_eporner_url(url):
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "Only Eporner links allowed"})
            }

        session = get_session()
        data = extract_with_retry(url, session, max_attempts=3)
        all_qualities = get_all_qualities(data.get("qualities", {}))

        # JSON output ke liye format banana
        final_qualities = {}
        for num, link in all_qualities:
            final_qualities[f"{num}p"] = link

        response_data = {
            "success": True if final_qualities else False,
            "title": data.get("title", "Unknown"),
            "thumbnail": data.get("thumbnail"),
            "qualities": final_qualities
        }

        return {
            "statusCode": 200,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*" # CORS allow karne ke liye
            },
            "body": json.dumps(response_data)
        }

    except Exception as e:
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e)})
        }
