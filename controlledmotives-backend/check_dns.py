import os
import sys
import json
from datetime import datetime, timezone

import requests
import dns.resolver

DOMAIN = "greyclo.com"
CLOUDFLARE_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN")
CLOUDFLARE_API_BASE = "https://api.cloudflare.com/client/v4"

session = requests.Session()


def cloudflare_get(endpoint, params=None):
    """Return the full parsed JSON response (includes 'result' and 'result_info')."""
    if not CLOUDFLARE_API_TOKEN:
        raise RuntimeError(
            "CLOUDFLARE_API_TOKEN is not set. "
            "Set it in Git Bash before running the script: "
            "export CLOUDFLARE_API_TOKEN='...'"
        )

    response = session.get(
        f"{CLOUDFLARE_API_BASE}{endpoint}",
        headers={
            "Authorization": f"Bearer {CLOUDFLARE_API_TOKEN}",
            "Content-Type": "application/json",
        },
        params=params,
        timeout=30,
    )
    response.raise_for_status()

    data = response.json()
    if not data.get("success"):
        raise RuntimeError(f"Cloudflare API error: {data.get('errors')}")

    return data


def cloudflare_get_all(endpoint, per_page=100):
    """Fetch every page of a list endpoint and return the combined 'result' list."""
    results = []
    page = 1
    while True:
        data = cloudflare_get(endpoint, {"per_page": per_page, "page": page})
        results.extend(data.get("result", []))
        total_pages = (data.get("result_info") or {}).get("total_pages", 1)
        if page >= total_pages:
            break
        page += 1
    return results


def query_dns(name, record_type, server=None):
    resolver = dns.resolver.Resolver(configure=True)
    resolver.lifetime = 5
    if server:
        resolver.nameservers = [server]
    try:
        answers = resolver.resolve(name, record_type)
        values = []
        for answer in answers:
            if record_type == "MX":
                values.append({
                    "priority": answer.preference,
                    "value": str(answer.exchange).rstrip(".").lower(),
                })
            elif record_type == "TXT":
                values.append("".join(
                    part.decode("utf-8", errors="replace")
                    for part in answer.strings
                ))
            else:
                values.append(str(answer).rstrip(".").lower())
        return sorted(values, key=lambda x: json.dumps(x, sort_keys=True))
    except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN):
        return []
    except Exception as exc:
        return [f"QUERY ERROR: {exc}"]


def normalize_cf(record):
    typ = record["type"]
    if typ == "MX":
        return {
            "priority": record.get("priority"),
            "value": record["content"].rstrip(".").lower(),
        }
    if typ == "TXT":
        return record["content"].strip('"')
    return record["content"].rstrip(".").lower()


def canon(items):
    return sorted(json.dumps(x, sort_keys=True) for x in items)


def main():
    print("=" * 72)
    print(f"DNS CONFIGURATION VS LIVE DNS — {DOMAIN}")
    print("Generated:", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"))
    print("=" * 72)

    zones = cloudflare_get("/zones", {"name": DOMAIN}).get("result", [])
    if not zones:
        sys.exit(f"No Cloudflare zone found for {DOMAIN}")

    zone = zones[0]
    print("\nCLOUDFLARE ZONE")
    print("Domain:", zone["name"])
    print("Zone status:", zone.get("status"))
    cf_ns = sorted(n.lower() for n in zone.get("name_servers", []))
    print("Cloudflare-assigned nameservers:", ", ".join(cf_ns))

    live_ns = query_dns(DOMAIN, "NS", "8.8.8.8")
    print("Nameservers currently delegated (public DNS):", ", ".join(live_ns) or "(none)")
    if live_ns == cf_ns:
        print("Delegation: OK — domain points at Cloudflare nameservers")
    else:
        print("Delegation: MISMATCH — domain is NOT delegated to the Cloudflare pair above;")
        print("            records configured in Cloudflare will not be live until it is.")

    cf_records = cloudflare_get_all(f'/zones/{zone["id"]}/dns_records')

    names = {
        DOMAIN: ["A", "AAAA", "MX", "TXT", "CNAME"],
        f"www.{DOMAIN}": ["A", "AAAA", "CNAME"],
    }

    print("\nCOMPARISON")
    print("Configured = Cloudflare API. Live = Google Public DNS (8.8.8.8).")
    print("-" * 72)

    for name, types in names.items():
        for typ in types:
            matching = [
                r for r in cf_records
                if r["name"].rstrip(".").lower() == name.lower() and r["type"] == typ
            ]
            configured = sorted(
                (normalize_cf(r) for r in matching),
                key=lambda x: json.dumps(x, sort_keys=True),
            )
            proxied = any(r.get("proxied") for r in matching)
            live = query_dns(name, typ, "8.8.8.8")

            print(f"\n{name}  [{typ}]")
            print("  CONFIGURED IN CLOUDFLARE:")
            print("   ", json.dumps(configured, ensure_ascii=False) if configured else "(none)")
            if proxied:
                print("    (proxied: public DNS will show Cloudflare IPs, not these values)")
            print("  CURRENTLY VISIBLE IN PUBLIC DNS:")
            print("   ", json.dumps(live, ensure_ascii=False) if live else "(none / no answer)")

            if proxied:
                print("  RESULT: SKIPPED — record is proxied")
            elif canon(configured) == canon(live):
                print("  RESULT: MATCH")
            else:
                print("  RESULT: MISMATCH — configured and public DNS differ")

    print("\nEXPECTED SHOPIFY TARGETS")
    print("  A     greyclo.com       -> 23.227.38.65")
    print("  CNAME www.greyclo.com   -> shops.myshopify.com")
    print("\nNOTE")
    print("This compares Cloudflare API configuration with public recursive DNS.")
    print("A pending zone means the live domain is still delegated to another nameserver pair.")
    print("Do not share your API token or this script with embedded credentials.")


if __name__ == "__main__":
    main()