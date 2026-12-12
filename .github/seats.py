"""Only a timestamp and three passenger totals may leave this process."""
import datetime as dt
import json
import os
import re
import sys
from urllib.request import Request, build_opener, HTTPRedirectHandler

FORMS = ("263407185959066", "263407665523056", "263408012935050")
END = dt.datetime(2026, 12, 22, 4, tzinfo=dt.timezone.utc)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def passengers(record):
    if record["status"] != "ACTIVE":
        if record["status"] in ("DELETED", "SPAM", "ARCHIVED"):
            return 0
        raise ValueError("unrecognized status")
    answers = record["answers"]
    response = answers["6"]["answer"].strip().lower()
    if response.startswith("no,") or response == "no":
        return 0
    if response != "yes" and not response.startswith("yes,"):
        raise ValueError("unknown RSVP")
    def count(q, optional=False):
        v = answers.get(q, {}).get("answer")
        if optional and v in (None, ""):
            return 0
        if not re.fullmatch(r"[0-9]{1,2}",str(v)):
            raise ValueError("invalid party size")
        return int(v)
    adults = count("7")
    if not adults:
        raise ValueError("missing adults")
    return adults + count("8", True)

def read_page(form, offset):
    url = f"https://api.jotform.com/form/{form}/submissions?limit=100&offset={offset}&orderby=id"
    request = Request(url, headers={"APIKEY":os.environ["JOTFORM_API_KEY"], "Accept":"application/json"})
    with build_opener(NoRedirect).open(request, timeout=20) as response:
        data = json.load(response)
    if data["responseCode"] != 200 or not isinstance(data["content"],list):
        raise ValueError("invalid API result")
    return data["content"]

def total(form, fetch=read_page):
    seen = set()
    result = 0
    for offset in range(0,10000,100):
        rows = fetch(form,offset)
        for row in rows:
            if str(row["form_id"]) != form or row["id"] in seen:
                raise ValueError("inconsistent page")
            seen.add(row["id"])
            result += passengers(row)
        if len(rows)<100:
            return result
    raise ValueError("too many submissions")

if __name__ == "__main__":
    now = dt.datetime.now(dt.timezone.utc)
    if now >= END:
        sys.exit(0)
    if not os.getenv("JOTFORM_API_KEY"):
        print("::warning::Waiting for JOTFORM_API_KEY. No counts published.")
        sys.exit(0)
    try:
        totals = [total(form) for form in FORMS]
    except Exception as exc:
        # Do not log payloads, keys, question text or personally identifiable data.
        sys.exit("No update. Check Jotform access and field mappings. Error type: "+type(exc).__name__)
    with open("seats.json","w") as out:
        json.dump({"updated":now.isoformat(timespec="seconds"),"seats":totals},out)
