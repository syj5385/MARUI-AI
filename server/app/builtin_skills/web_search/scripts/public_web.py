"""Use the public HTTPS reader with the permissions of the current service."""
def run(job, operation):
    action = {"web_search": "web.search", "web_open": "web.open"}[job["entry"]]
    return operation(action, **job["arguments"])
