"""Seed discovery: produce candidate judol domains.

TODO(discovery): implement the logic (to be specified). Candidate sources:

* Search-engine dorks ("RTP", "slot gacor", "deposit pulsa", site: variants)
* Ad libraries (Google Ads Transparency, Meta Ad Library)
* Passive data: certificate SAN siblings + our own scan records
  (:mod:`app.discovery.infra` — the in-house crt.sh/urlscan.io replacement),
  passive DNS
* Existing blocklists (Komdigi / TrustPositif), reports
* Forum / Telegram / social signals

Rules the output must respect:
* return *registered domains*, not subdomains (domain-farm rule = 0 points);
* dedup across sources;
* never include domains already submitted by the team (no same-seed resubmit).
"""

from __future__ import annotations


def discover_seeds(*args: object, **kwargs: object) -> list[str]:
    raise NotImplementedError("discovery.seeds.discover_seeds not implemented yet")
