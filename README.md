# Employee Onboarding Checklist

Turn a role-based IT template and a local intake record into a checklist. It
orders tasks by prerequisites, computes workday deadlines, and reports ready,
blocked, complete and overdue tasks. It does not provision accounts, send
emails, or make changes to a real onboarding system. Python 3.10+, standard library only.

    python onboarding_checklist.py template.json intake.json --as-of 2026-12-17
    python onboarding_checklist.py template.json intake.json --format csv

Templates list known roles, optional holidays, and tasks. Each task has an ID,
title, owner/team, and a `due_business_days` offset after the first working day
on or after the start date. Optional `roles` limits a task to certain roles;
optional `requires` lists prerequisite IDs. Holidays are local calendar dates
chosen by the team. A task is overdue the day after its deadline. Blocked work
can be overdue too. Exit 2 indicates invalid or unreadable input; an overdue
task does not cause a failing exit status.

An intake record has a reference, role, start date and optional completed
task IDs. Use a case reference rather than a person's name. To update progress,
add a completed ID to the intake JSON and rerun. The input files aren't changed.
Invalid completion order, dependency cycles, and deadlines that precede
prerequisite deadlines are reported instead of producing a misleading plan.

## Exercise

Run the sample and explain why the start date moves to Tuesday. In a copy of
the intake, mark `mfa` complete, rerun, and identify what becomes ready.
Switch the role to developer and note what changes. Use fictional data in
screenshots and public reports.

    python -m unittest discover -v
