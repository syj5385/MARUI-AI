from types import SimpleNamespace

import pytest

from app.tool_packages import prune_images


@pytest.mark.asyncio
async def test_dependency_images_keep_newest_and_protect_in_use():
    scope, busy_scope, other_scope = ("a" * 64, "b" * 64, "c" * 64)

    def ref(key, plan):
        return f"marui-deps-{key}:{plan * 64}"

    images = {
        ref(scope, "1"): "newest",
        ref(scope, "2"): "referenced",
        ref(scope, "3"): "recent",
        ref(scope, "4"): "remove",
        ref(busy_scope, "1"): "busy-new",
        ref(busy_scope, "2"): "busy-old",
        ref(other_scope, "1"): "only",
        "marui-deps-unrelated:latest": "unrelated",
    }
    removed = []

    async def docker(*args):
        match args:
            case ("image", "ls", *_):
                return "\n".join(f"{name} {image}" for name, image in images.items())
            case ("container", "ls", *_):
                return "stopped"
            case ("container", "inspect", "--format", "{{.Image}}", "stopped"):
                return "referenced"
            case ("image", "inspect", "--format", "{{.Id}} {{.Created}}", *ids):
                return "\n".join(
                    f"{image} 2026-12-{'25' if image == 'newest' else '24'}T00:00:00Z"
                    for image in ids
                )
            case ("image", "inspect", "--format", "{{.Id}}", name):
                return images[name]
            case ("image", "rm", "--no-prune", name):
                removed.append(name)
                del images[name]
                return ""
            case _:
                pytest.fail(f"Unexpected Docker call {args!r}")

    pool = SimpleNamespace(docker=docker, active={"job": {"spec": {"scope": busy_scope}}})
    await prune_images(pool, {ref(scope, "3"): 10})
    assert removed == [ref(scope, "4")]
    await prune_images(pool, {})
    assert removed == [ref(scope, "4"), ref(scope, "3")]
    assert ref(scope, "1") in images and ref(scope, "2") in images
    assert ref(busy_scope, "2") in images and "marui-deps-unrelated:latest" in images
