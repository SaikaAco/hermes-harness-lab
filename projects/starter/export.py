import argparse
import hashlib
import os
from pathlib import Path


VERSION = "1.0.0"
STARTER = Path(__file__).resolve().parent
LAB = STARTER.parents[1]
MODULES = {
    "principles": "4da81a811d51051407ff7eb14f6ba849cd48760ebebafa9ea716f0481af8cef9",
    "permissions": "dbe3586229a350742db12fd96be387b6d550c591e765a59c9cc66910f647ffd0",
    "roles": "95575001442186ab71810fa735c35d91a18c42048d46b8e6b4edab39a8bead52",
    "research": "2d58139c9102a621f5b21c19d200a8fedac6a33520f35bf00dfe3c1c635c6f94",
    "wiki": "69d8dd44c0584978fe3a5d748ee1028ac0cb7c8f93c2cfbdedb34f20ad083e69",
    "development": "8a25b8d37fb291bfd72427257aa17eda054da40e27814879759e96c6bb6df012",
    "delegation": "6ad5d10503efd2ff74d98c69902917d30eee5ec2ccbeabd75057e1f828374a12",
    "testing": "26f00afaa886dfabba830d200e23073c4db6d954cf28df5518db651ef1f57f5f",
    "workspace": "42ee1b1a93f43a2b26683461c1090b4270092ced66d8b3fb851b0a2b43b99066",
}
NOTICES = {
    "LICENSE": "821556e6336796450ab852d375117b48a4887e71d255794fd6318d99982a5ab6",
    "NOTICE.md": "10be7bb86a593ed4575d035e996fc6b2322eb3f828f4ad0606dafb4dd28a7ae0",
}
TRIGGERS = {
    "principles": "Before choosing an approach or deciding whether a change is needed",
    "permissions": "Before acting on instructions, permissions or a continuation",
    "roles": "When setting a role or its access boundaries",
    "research": "When investigating an external claim",
    "wiki": "When maintaining a shared knowledge collection",
    "development": "At development setup, before implementation and at ticket or handoff boundaries",
    "delegation": "Before delegating work or acting on a worker result",
    "testing": "Before collecting or running tests or probes",
    "workspace": "Before creating working copies, handing off files or cleaning up",
}


def review_path(path):
    path = path.absolute()
    if not path.name or path.name.startswith(".") or ".." in path.parts:
        raise ValueError("use a plain name and a path without '..'")
    if ".hermes" in (part.casefold() for part in path.parts):
        raise ValueError("choose a location outside Hermes homes")
    home = os.environ.get("HERMES_HOME")
    if home:
        root = Path(home).expanduser().resolve()
        if within(path, root):
            raise ValueError("choose a location outside HERMES_HOME")
    if path.parent.resolve(strict=True) != path.parent or path.is_symlink():
        raise ValueError("use an existing parent and no symbolic links")
    return path


def within(path, root):
    return Path(str(path).casefold()).is_relative_to(str(root).casefold())


def read_pinned(path, digest):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 131072:
        raise ValueError(f"expected a regular starter input: {path.name}")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"wrong bytes for {path.name}; expected SHA-256 {digest}")
    return data


def assemble(selected, rules, project):
    files = {name: read_pinned(LAB / name, digest) for name, digest in NOTICES.items()}
    index = [
        f"# Hermes Harness Lab · Portable starter {VERSION}",
        "",
        "These are independent instructions, not software-enforced permissions.",
        "Review one relevant file, then supply it with your task and local limits.",
        "To stop using it, omit it and withdraw only references you added with permission.",
        "Keep existing safeguards. Keep the Lab LICENSE and NOTICE.md with Lab material.",
        "",
        "| Component | File | SHA-256 |",
        "|---|---|---|",
    ]
    routes = [
        f"# Project instructions · Hermes Harness Lab {VERSION}",
        "",
        "Read the applicable files relative to this directory. Reuse complete current guidance;",
        "reload missing, changed or uncertain text. These instructions grant no permissions.",
        "Preserve existing rules. Stop the affected action if required guidance is unavailable.",
        "",
    ]
    for key, digest in MODULES.items():
        if key not in selected:
            continue
        if key == "development":
            name = "BUILDING_RULES.md"
            source = review_path(rules)
        else:
            name = f"{key}.md"
            source = STARTER / name
        files[name] = read_pinned(source, digest)
        index.append(f"| {key} | [{name}]({name}) | `{digest}` |")
        if project:
            routes.append(f"- {TRIGGERS[key]}, apply `guidance/{name}`.")
    if "development" in selected:
        index.extend([
            "",
            "The locally supplied rulebook is separate from the Lab license. See",
            "[Agent Building Rules](https://github.com/SaikaAco/agent-building-rules#acknowledgments)",
            "for attribution. Check permission before reuse or redistribution.",
        ])
    files["README.md"] = ("\n".join(index) + "\n").encode("utf-8")
    if project:
        files = {f"guidance/{name}": data for name, data in files.items()}
        files["AGENTS.md"] = ("\n".join(routes) + "\n").encode("utf-8")
    return files


def main():
    parser = argparse.ArgumentParser(description="Export portable guidance offline.", allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="include development and every Lab module")
    group.add_argument("--only", choices=MODULES, nargs="+", action="extend")
    parser.add_argument("--rules", type=Path, help="local public BUILDING_RULES.md for development")
    parser.add_argument("--project", action="store_true", help="opt in to a new project with AGENTS.md")
    parser.add_argument("--out", required=True, type=Path, help="new review directory outside the Lab")
    args = parser.parse_args()
    selected = list(MODULES) if args.all else args.only
    if len(set(selected)) != len(selected):
        parser.error("select each component once")
    if ("development" in selected) != (args.rules is not None):
        parser.error("provide --rules exactly when selecting development (including --all)")
    try:
        output = review_path(args.out)
        if within(output, LAB):
            parser.error("choose an output directory outside the Lab")
        files = assemble(selected, args.rules, args.project)
        output.mkdir(mode=0o700)
        if args.project:
            (output / "guidance").mkdir(mode=0o700)
        for name, data in files.items():
            with (output / name).open("xb") as stream:
                stream.write(data)
    except (ValueError, OSError, RuntimeError) as error:
        parser.error(str(error))
    start = "AGENTS.md" if args.project else "README.md"
    print(f"Starter {VERSION}: {len(selected)} components. Open {output / start}")


if __name__ == "__main__":
    main()
