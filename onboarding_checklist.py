#!/usr/bin/env python3
"""Plan a dependency-aware IT onboarding checklist from a local JSON template."""
import argparse
import csv
from datetime import date, timedelta
import json
from pathlib import Path
import re
import sys

MAX_FILE = 256 * 1024
WORKDAY = timedelta(days=1)


def text(value, field):
    if not isinstance(value, str) or not value.strip() or len(value) > 160:
        raise ValueError(f"{field} needs 1–160 characters")
    return value.strip()


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", value):
        raise ValueError("task IDs must use up to 40 lowercase letters, digits or hyphens")
    return value


def iso_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value, re.ASCII):
        raise ValueError("dates must use YYYY-MM-DD")
    return date.fromisoformat(value)


def strings(value, field):
    if not isinstance(value, list):
        raise ValueError(f"{field} must be an array")
    return [text(x, field) for x in value]


def load(path):
    with path.open("rb") as handle:
        buf = handle.read(MAX_FILE + 1)
    if len(buf) > MAX_FILE:
        raise ValueError(f"{path.name} exceeds the 256 KiB file limit")
    value = json.loads(buf)
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return value


def business_day(day, count, holidays):
    """Day 0 is the first workday at or after start, not a weekend/holiday."""
    while day.weekday() > 4 or day in holidays:
        day += WORKDAY
    while count:
        day += WORKDAY
        if day.weekday() < 5 and day not in holidays:
            count -= 1
    return day


def selected_tasks(template, role):
    tasks = template.get("tasks")
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= 300:
        raise ValueError("template needs 1–300 tasks")
    known_roles = strings(template.get("roles"), "roles")
    if role not in known_roles:
        raise ValueError("role isn't listed in the template")
    selected = {}
    seen = set()
    for task in tasks:
        if not isinstance(task, dict):
            raise ValueError("each task must be an object")
        key = identifier(task.get("id"))
        if key in seen:
            raise ValueError(f"duplicate task ID: {key}")
        seen.add(key)
        roles = strings(task.get("roles", []), "task roles")
        if set(roles).difference(known_roles):
            raise ValueError(f"unknown role in task: {key}")
        due = task.get("due_business_days")
        if type(due) is not int or not 0 <= due <= 60:
            raise ValueError(f"{key}: due_business_days must be an integer from 0 to 60")
        needs = [identifier(x) for x in strings(task.get("requires", []), "requires")]
        if len(needs) != len(set(needs)):
            raise ValueError(f"{key}: duplicate dependency")
        if not roles or role in roles:
            selected[key] = {
                "task_id": key, "title": text(task.get("title"), "title"),
                "owner": text(task.get("owner"), "owner"), "offset": due, "requires": needs,
            }
    for key, item in selected.items():
        for need in item["requires"]:
            if need not in selected:
                raise ValueError(f"{key}: dependency {need} is unavailable for the selected role")
            if selected[need]["offset"] > item["offset"]:
                raise ValueError(f"{key}: dependency {need} is due after this task")
    ordered = []
    placed = set()
    while len(ordered) != len(selected):
        ready = [item for key, item in selected.items()
                 if key not in placed and set(item["requires"]) <= placed]
        if not ready:
            raise ValueError("selected tasks have a dependency cycle")
        item = min(ready, key=lambda row: (row["offset"], row["task_id"]))
        ordered.append(item)
        placed.add(item["task_id"])
    return ordered


def compile_plan(template, intake, as_of):
    role = text(intake.get("role"), "role")
    reference = text(intake.get("reference"), "reference")
    start = iso_date(intake.get("start_date"))
    holidays = {iso_date(x) for x in strings(template.get("holidays", []), "holidays")}
    done = {identifier(x) for x in strings(intake.get("completed", []), "completed")}
    tasks = selected_tasks(template, role)
    if done - {t["task_id"] for t in tasks}:
        raise ValueError("completed contains a task outside the selected role")
    rows = []
    for task in tasks:
        due = business_day(start, task["offset"], holidays)
        missing = [dep for dep in task["requires"] if dep not in done]
        completed = task["task_id"] in done
        if completed and missing:
            raise ValueError(f"{task['task_id']}: completed before its prerequisites")
        rows.append({
            "task_id": task["task_id"], "title": task["title"], "owner": task["owner"],
            "due": due.isoformat(), "status": "complete" if completed else "blocked" if missing else "ready",
            "blocked_by": missing, "overdue": due < as_of and not completed,
        })
    return {
        "reference": reference, "role": role, "as_of": as_of.isoformat(), "tasks": rows,
        "summary": {**{s: sum(t["status"] == s for t in rows)
                        for s in ("complete", "ready", "blocked")},
                    "overdue": sum(t["overdue"] for t in rows)},
    }


def csv_cell(value):
    if isinstance(value, str) and (
            value.startswith(("\t", "\r", "\n"))
            or value.lstrip().startswith(("=", "+", "-", "@"))):
        return "'" + value
    return value


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("template", type=Path)
    cli.add_argument("intake", type=Path)
    cli.add_argument("--as-of", type=iso_date, default=date.today())
    cli.add_argument("--format", choices=("json", "csv"), default="json")
    args = cli.parse_args(argv)
    try:
        plan = compile_plan(load(args.template), load(args.intake), args.as_of)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        print(f"Cannot build checklist: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(plan, indent=2))
    else:
        w = csv.writer(sys.stdout, lineterminator="\n")
        fields = ("task_id", "title", "owner", "due", "status", "blocked_by", "overdue")
        w.writerow(fields)
        for row in plan["tasks"]:
            values = [row[k] for k in fields]
            values[5] = "; ".join(values[5])
            w.writerow(map(csv_cell, values))
    return 0


if __name__ == "__main__":
    sys.exit(main())
