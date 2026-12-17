"""School email rules: consumer-mail blocklist, recognised Canadian school domains, admin-approved domains."""
from __future__ import annotations

from fastapi import HTTPException

from core import db

CONSUMER_DOMAINS = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com", "yahoo.ca",
                    "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com", "msn.com", "gmx.com", "mail.com"}

KNOWN_SCHOOL_DOMAINS = {
    "utoronto.ca", "mail.utoronto.ca", "mcgill.ca", "mail.mcgill.ca", "ubc.ca", "student.ubc.ca", "queensu.ca",
    "uwaterloo.ca", "yorku.ca", "concordia.ca", "uottawa.ca", "ualberta.ca", "umanitoba.ca", "dal.ca", "sfu.ca",
    "torontomu.ca", "ryerson.ca", "carleton.ca", "ucalgary.ca", "usask.ca", "uvic.ca", "uwo.ca", "mcmaster.ca",
    "smu.ca", "acadiau.ca", "unb.ca", "mun.ca", "upei.ca", "algonquincollege.com", "senecapolytechnic.ca", "humber.ca",
    "georgebrown.ca", "sheridancollege.ca", "conestogac.on.ca", "polymtl.ca", "hec.ca", "usherbrooke.ca", "ulaval.ca",
    "umontreal.ca", "uqam.ca",
}


def email_domain(email: str) -> str:
    return email.lower().strip().split("@")[-1]


def is_consumer_domain(email: str) -> bool:
    return email_domain(email) in CONSUMER_DOMAINS


def school_domain_status(email: str) -> str:
    """'known' = recognised school; 'unknown' = allowed but queued for admin review. Consumer mail is rejected."""
    domain = email_domain(email)
    if domain in CONSUMER_DOMAINS:
        raise HTTPException(400, "Use your school email (e.g. name@mail.utoronto.ca)")
    if domain in KNOWN_SCHOOL_DOMAINS or any(domain.endswith("." + d) for d in KNOWN_SCHOOL_DOMAINS):
        return "known"
    return "unknown"


async def domain_known(email: str) -> bool:
    """Built-in list, or a domain an admin approved from the review queue."""
    if school_domain_status(email) == "known":
        return True
    return bool(await db.approved_school_domains.find_one({"domain": email_domain(email)}))
