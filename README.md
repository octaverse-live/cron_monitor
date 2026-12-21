<p align="center"><img src="octaverse_cron_monitor/static/description/banner.png" alt="Odoo Scheduled Action Monitoring: Cron Alerts When a Job Fails, Runs Late or Is Switched Off in Odoo 20" width="100%"></p>

# Odoo Scheduled Action Monitoring: Cron Alerts When a Job Fails, Runs Late or Is Switched Off in Odoo 20

Know when a scheduled action (cron) fails, runs late, gets stuck or is switched off by Odoo, and when emails fail or pile up, with alerts in Discuss and by email, a health list and a run log.

Octaverse Scheduled Action Monitor is a free, open-source module by [Octaverse](https://octaverse.live) for Odoo 20 Community and Enterprise.

> **Step-by-step guide:** [scheduled action monitoring in Odoo 20](https://octaverse.live/knowledge-hub/odoo-scheduled-action-cron-monitoring), with screenshots, a 2:36 video walkthrough and a free [Scheduled Action Runbook (Excel)](https://github.com/octaverse-live/knowledge-hub/raw/refs/heads/main/Scheduled_Action_Runbook.xlsx).

## Screenshots

<p align="center"><img src="octaverse_cron_monitor/static/description/screenshots/02.jpg" alt="Odoo 20 Scheduled Action Monitor: Scheduled actions that need attention" width="100%"><br><em>Scheduled actions that need attention</em></p>

<p align="center"><img src="octaverse_cron_monitor/static/description/screenshots/03.jpg" alt="Odoo 20 Scheduled Action Monitor: Alerts in a Discuss channel" width="100%"><br><em>Alerts in a Discuss channel</em></p>

<p align="center"><img src="octaverse_cron_monitor/static/description/screenshots/06.jpg" alt="Odoo 20 Scheduled Action Monitor: A failed run with its traceback" width="100%"><br><em>A failed run with its traceback</em></p>

<p align="center"><img src="octaverse_cron_monitor/static/description/screenshots/10.jpg" alt="Odoo 20 Scheduled Action Monitor: The alert resolved on its own" width="100%"><br><em>The alert resolved on its own</em></p>

## Features

- **Health** list of every scheduled action: status (OK, Failing, Late, Stuck, Switched off by Odoo, Off, Never run),
  last success, next run, last duration, failures and last error, with Run Now and the run history.
- **Run log**: every run of every scheduled action with start, finish, duration, result, error and traceback. Written
  on a separate database connection, so failed runs are kept even when the job's transaction rolls back.
- **Alerts** for failing (N failures in a row), late (next run too far in the past), stuck (run too long) and
  switched-off jobs (catches Odoo's own deactivation notice), failed emails and an email backlog.
- **One alert per problem**: posted on the alert, emailed to chosen users and posted in a Discuss channel; reminders
  while it lasts; resolved automatically at the next check once fixed, or by hand.
- A banner and recent runs on the scheduled action form.
- Checks every 15 minutes; run log kept 30 days by default.

## Configuration

*Scheduled Actions Monitor › Settings*: alert recipients, Discuss channel, reminder interval, failures before an
alert, late and stuck thresholds (minutes), email queue limits, run log retention. The app menu is for
administrators (Settings group).

## Next to Odoo

Odoo writes scheduled action errors to the server log and switches a job off after 5 failures over 7 days, with only
a log warning. This app makes both visible.

## License

LGPL-3.

## In the guide

The guide walks through a real scenario in Odoo 20. Jump to:

- [What Odoo Does](https://octaverse.live/knowledge-hub/odoo-scheduled-action-cron-monitoring#native)
- [Health at a Glance](https://octaverse.live/knowledge-hub/odoo-scheduled-action-cron-monitoring#health)
- [Alerts in Discuss](https://octaverse.live/knowledge-hub/odoo-scheduled-action-cron-monitoring#discuss)
- [Why a Job Fails](https://octaverse.live/knowledge-hub/odoo-scheduled-action-cron-monitoring#fails)

## FAQ

### How do I know when an Odoo scheduled action fails?

Odoo writes the error to the server log only. This app logs every run with its error and traceback, and opens an alert in Discuss and by email when a job fails, runs late, gets stuck or is switched off.

### Why did Odoo deactivate my scheduled action?

Odoo switches a scheduled action off after 5 failures in a row over at least 7 days. The app catches that and alerts you, so it doesn't stay off unnoticed.

### Does it work on Odoo Community?

Yes. It depends on Discuss (mail) only.

## Requirements

- Odoo 20.0, Community or Enterprise (tested on both)
- Depends on: Discuss

## Installation

1. Clone the repository (`git clone -b 20.0 https://github.com/octaverse-live/cron_monitor.git`) and add it to your addons path, or install the
   module from the [Odoo Apps store](https://apps.odoo.com/apps/modules/20.0/octaverse_cron_monitor).
2. Restart Odoo, turn on developer mode, then *Apps › Update Apps List*.
3. Search for **Octaverse Scheduled Action Monitor** and click **Activate**.

## Running the tests

```bash
odoo-bin -d <database> -i octaverse_cron_monitor --test-tags /octaverse_cron_monitor --stop-after-init
```

12 automated tests, run on Odoo 20 Community and Enterprise.


## Support

Questions and bug reports: open an issue in this repository or write to
[support@octaverse.live](mailto:support@octaverse.live). More Odoo guides on the [Octaverse knowledge hub](https://octaverse.live/knowledge-hub/).

## License

LGPL-3.
