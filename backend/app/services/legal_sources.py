import logging
import re

from urllib.parse import urlsplit, urlunsplit

import httpx

from app.core.config import settings


logger = logging.getLogger(__name__)


# ==========================================
# OFFICIAL LEGAL SOURCES
# ==========================================

OFFICIAL_SOURCES = [

    {
        "title": "India Code — Central and state legislation",
        "url": "https://www.indiacode.nic.in/"
    },

    {
        "title": "Supreme Court of India",
        "url": "https://www.sci.gov.in/"
    },

    {
        "title": "eCourts Services",
        "url": "https://ecourts.gov.in/"
    },

    {
        "title": "Department of Justice",
        "url": "https://doj.gov.in/"
    },

    {
        "title": "Legislative Department",
        "url": "https://legislative.gov.in/"
    },

    {
        "title": "e-Gazette of India",
        "url": "https://egazette.nic.in/"
    },

    {
        "title": "National Portal of India",
        "url": "https://www.india.gov.in/"
    },

]


OFFICIAL_DOMAINS = [

    "indiacode.nic.in",
    "sci.gov.in",
    "ecourts.gov.in",
    "doj.gov.in",
    "legislative.gov.in",
    "egazette.nic.in",
    "egazette.gov.in",
    "lawmin.gov.in",
    "telangana.gov.in",
    "tshc.gov.in",
    "nalsa.gov.in",
    "mha.gov.in",
    "labour.gov.in",
    "consumeraffairs.gov.in",
    "mca.gov.in",
    "meity.gov.in",

]


# ==========================================
# PRIVACY-SAFE LEGAL SEARCH TOPICS
# ==========================================

TOPICS = [

    (
        r"\b(?:rent(?:al)?|tenan(?:t|cy)|lease|landlord|lessor|lessee)\b",

        "lease of immovable property tenancy rental agreement "
        "Transfer of Property Act Registration Act stamp duty"
    ),

    (
        r"\b(?:employment|employee|employer|wages|salary|termination|labour)\b",

        "employment contract wages labour legislation termination"
    ),

    (
        r"\b(?:consumer|defective product|refund|consumer complaint)\b",

        "Consumer Protection Act consumer rights remedies"
    ),

    (
        r"\b(?:divorce|maintenance|custody|marriage|matrimonial)\b",

        "family law marriage divorce maintenance custody legislation"
    ),

    (
        r"\b(?:fir|criminal|offence|offense|police complaint|arrest)\b",

        "criminal law criminal procedure legislation BNS BNSS evidence"
    ),

    (
        r"\b(?:sale deed|property|mortgage|title deed|immovable)\b",

        "immovable property transfer registration legislation"
    ),

    (
        r"\b(?:contract|agreement|breach|indemnity|guarantee)\b",

        "Indian Contract Act agreement enforceability obligations breach remedies"
    ),

]


# ==========================================
# OFFICIAL PORTAL CONTEXT
# ==========================================

def source_context(state):

    links = "\n".join(

        f"- {source['title']}: {source['url']}"

        for source in OFFICIAL_SOURCES

    )

    return (

        "Official source-discovery portals "
        "(not retrieved evidence or proof of applicability):\n"

        + links

        + f"\nSelected state/UT: {state}. "
          "Never invent direct URLs."

    )


# ==========================================
# VALIDATE OFFICIAL SOURCE URL
# ==========================================

def _official_url(value):

    if not isinstance(value, str) or len(value) > 2048:

        return None

    if any(ord(char) <= 32 for char in value) or "\\" in value:

        return None

    try:

        parsed = urlsplit(value)

        host = (parsed.hostname or "").lower()

        if (

            parsed.scheme != "https"

            or parsed.username is not None

            or parsed.password is not None

            or parsed.port not in (None, 443)

        ):

            return None

        allowed = any(

            host == domain

            or host.endswith("." + domain)

            for domain in OFFICIAL_DOMAINS

        )

        if not allowed:

            return None

        return urlunsplit((

            "https",

            host,

            parsed.path or "/",

            parsed.query,

            ""

        ))

    except (ValueError, TypeError):

        return None


# ==========================================
# FILTER RETRIEVED SOURCES
# ==========================================

def filter_sources(results):

    sources = []

    seen = set()

    if not isinstance(results, list):

        return sources

    for result in results:

        if not isinstance(result, dict):

            continue

        url = _official_url(
            result.get("url")
        )

        title = result.get("title")

        content = result.get("content")

        if (

            not url

            or url in seen

            or not isinstance(title, str)

            or not title.strip()

        ):

            continue

        if (

            not isinstance(content, str)

            or not content.strip()

        ):

            continue

        seen.add(url)

        sources.append({

            "id": len(sources) + 1,

            "title": title.strip()[:300],

            "url": url,

            "excerpt": content.strip()[:1800],

        })

        if len(sources) == 5:

            break

    return sources


# ==========================================
# VALIDATE JURISDICTION
# ==========================================

def _safe_jurisdiction(state):

    name = (state or "").strip().casefold()

    names = (

        "Andhra Pradesh",
        "Arunachal Pradesh",
        "Assam",
        "Bihar",
        "Chhattisgarh",
        "Goa",
        "Gujarat",
        "Haryana",
        "Himachal Pradesh",
        "Jharkhand",
        "Karnataka",
        "Kerala",
        "Madhya Pradesh",
        "Maharashtra",
        "Manipur",
        "Meghalaya",
        "Mizoram",
        "Nagaland",
        "Odisha",
        "Punjab",
        "Rajasthan",
        "Sikkim",
        "Tamil Nadu",
        "Telangana",
        "Tripura",
        "Uttar Pradesh",
        "Uttarakhand",
        "West Bengal",
        "Delhi",
        "Jammu and Kashmir",
        "Ladakh",
        "Chandigarh",
        "Puducherry",
        "Andaman and Nicobar Islands",
        "Lakshadweep",
        "Dadra and Nagar Haveli and Daman and Diu",
        "India",

    )

    for item in names:

        if name in (

            item.casefold(),

            item.casefold() + ", india"

        ):

            return item

    return "India"


# ==========================================
# RETRIEVE OFFICIAL LEGAL SOURCES
# ==========================================

async def retrieve_document_sources(text, state):

    api_key = (

        getattr(settings, "tavily_api_key", "") or ""

    ).strip()

    if not api_key:

        return [], "not_configured"


    # Identify the legal topic locally.
    # Never send the actual document to Tavily.

    topic = next(

        (

            topic

            for pattern, topic in TOPICS

            if re.search(pattern, text, re.I)

        ),

        None

    )

    if topic is None:

        return [], "no_topic"


    state = _safe_jurisdiction(state)


    payload = {

        "query": (
            f"India official legislation {topic} "
            f"jurisdiction {state}"
        ),

        "search_depth": "basic",

        "max_results": 5,

        "topic": "general",

        "include_domains": OFFICIAL_DOMAINS,

        "include_answer": False,

        "include_raw_content": False,

    }

    try:

        async with httpx.AsyncClient(

            timeout=20.0,

            follow_redirects=False

        ) as client:

            response = await client.post(

                "https://api.tavily.com/search",

                json=payload,

                headers={

                    "Authorization": f"Bearer {api_key}",

                    "Content-Type": "application/json"

                }

            )

        if not response.is_success:

            logger.warning(

                "Legal source retrieval HTTP %s",

                response.status_code

            )

            return [], "unavailable"

        data = response.json()

        sources = (

            filter_sources(
                data.get("results", [])
            )

            if isinstance(data, dict)

            else []

        )

        return (

            sources,

            "retrieved" if sources else "no_results"

        )

    except (

        httpx.HTTPError,

        ValueError,

        TypeError

    ):

        logger.warning(

            "Official source retrieval unavailable."

        )

        return [], "unavailable"