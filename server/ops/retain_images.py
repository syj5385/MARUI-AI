"""Host-side post-deploy retention for Marui. No daemon, global prune or forced removal."""
import argparse
from collections import defaultdict
import subprocess

REPOS = {"codex": "llm-gateway-codex", "claude": "llm-gateway-claude",
         "gateway": "llm-gateway-gateway", "runner-controller": "llm-gateway-runner-controller",
         "antigravity": "llm-gateway-antigravity"}


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).splitlines()


def inventory(repo):
    tags = defaultdict(list)
    for line in docker("image", "ls", "--no-trunc", "--format", "{{.Repository}} {{.Tag}} {{.ID}}", repo):
        name, tag, image = line.split()
        if name == repo and tag != "<none>":
            tags[image].append(tag)
    if not tags:
        return {}, {}
    created = dict(line.split() for line in docker("image", "inspect", "--format", "{{.Id}} {{.Created}}", *tags))
    if created.keys() != tags.keys():
        raise RuntimeError("Image inventory changed during inspection")
    return {i: sorted(values) for i,values in tags.items()}, created


def plan(tags, created, used):
    latest, = [i for i in tags if "latest" in tags[i]]
    others = sorted((i for i in tags if i != latest), key=lambda i: (created[i], i), reverse=True)
    keep = [latest, *others[:1]]
    remove = [i for i in others[1:] if i not in used and created[i] < created[latest]]
    return keep, remove


def containers():
    ids = docker("container", "ls", "--all", "--quiet", "--no-trunc")
    if not ids:
        return set()
    return set(docker("container", "inspect", "--format", "{{.Image}}", *ids))


def process(service, save_current=False, apply=False):
    repo = REPOS[service]
    tags, created = inventory(repo)
    if not tags:
        print(service, "no tagged images")
        return
    keep, remove = plan(tags, created, containers())
    latest = keep[0]
    print(service, "versions", len(tags), "keep", [i[7:19] for i in keep],
          "protected", len(tags)-len(keep)-len(remove), "old versions", len(remove), flush=True)
    if not (save_current or apply):
        return
    # Never rotate images while latest is untested or the service is not running it.
    running = docker("container", "inspect", "--format",
                     '{{.Image}} {{.State.Running}} {{with index .State "Health"}}{{.Status}}{{else}}running{{end}}',
                     repo+"-1")
    if running not in ([latest+" true healthy"], [latest+" true running"]):
        raise RuntimeError(service+" is not running the verified latest image")
    if save_current:
        if tags[latest] == ["latest"]:
            docker("image", "tag", latest, repo+":rollback-"+latest[7:19])
        return
    if not remove:
        return
    if inventory(repo) != (tags, created) or containers().intersection(remove):
        raise RuntimeError("References changed. Inspect again before cleanup.")
    refs = [repo+":"+tag for image in remove for tag in tags[image]]
    docker("image", "rm", "--no-prune", *refs)
    after, _ = inventory(repo)
    if not set(keep).issubset(after) or "latest" not in after[latest] or set(remove).intersection(after):
        raise RuntimeError("Unexpected image references after cleanup")
    print(service, "removed tags", len(refs), "remaining versions", len(after), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--save-current", action="store_true", help="tag current image before building")
    flags.add_argument("--apply", action="store_true", help="remove unused versions older than the last two")
    parser.add_argument("services", nargs="+", choices=tuple(REPOS))
    options = parser.parse_args()
    for name in options.services:
        process(name, options.save_current, options.apply)
