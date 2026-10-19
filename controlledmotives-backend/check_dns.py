
import dns.resolver

domain = "greyclo.com"

record_types = ["A", "AAAA", "CNAME", "MX", "TXT", "NS", "SOA", "CAA"]

for record_type in record_types:
    print(f"\n--- {record_type} records for {domain} ---")

    try:
        answers = dns.resolver.resolve(
            domain,
            record_type,
            lifetime=10
        )

        for record in answers:
            print(record.to_text())

    except dns.resolver.NoAnswer:
        print("No records of this type.")
    except dns.resolver.NXDOMAIN:
        print("Domain does not exist.")
    except dns.resolver.NoNameservers:
        print("No nameservers responded.")
    except dns.exception.Timeout:
        print("DNS query timed out.")
    except Exception as e:
        print(f"Error: {e}")
