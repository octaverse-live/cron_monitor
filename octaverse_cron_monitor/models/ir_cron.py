import logging
import re
import time
import traceback
from datetime import timedelta

import odoo
from odoo import api, fields, models

from .cron_monitor import fmt_minutes

_logger = logging.getLogger(__name__)

STATUS = [("ok", "OK"), ("failing", "Failing"), ("late", "Late"), ("stuck", "Stuck"),
          ("deactivated", "Switched off by Odoo"), ("off", "Off"), ("never", "Never run")]


class IrCron(models.Model):
    _inherit = "ir.cron"

    mon_status = fields.Selection(STATUS, string="Health", compute="_compute_mon", search="_search_mon_status")
    mon_last_state = fields.Selection([("running", "Running"), ("done", "Done"), ("failed", "Failed")],
                                      string="Last Run", compute="_compute_mon")
    mon_last_start = fields.Datetime(string="Last Started", compute="_compute_mon")
    mon_last_duration = fields.Float(string="Last Duration (s)", compute="_compute_mon", digits=(16, 1))
    mon_last_error = fields.Char(string="Last Error", compute="_compute_mon")
    mon_late_by = fields.Char(string="Late By", compute="_compute_mon")
    mon_run_ids = fields.One2many("cron.monitor.run", "cron_id", string="Runs")
    mon_alert_count = fields.Integer(string="Open Alerts", compute="_compute_mon")

    # ------------------------------------------------------------------ run log
    def _mon_cursor(self):
        """A separate cursor, so the log survives the job's rollback. Inside tests, the test cursor."""
        if odoo.modules.module.current_test:
            return None
        return self.pool.cursor()

    def _mon_write(self, sql, params):
        cr = self._mon_cursor()
        if cr is None:
            self.env.cr.execute(sql, params)
            return self.env.cr.fetchone() if "RETURNING" in sql else None
        with cr:
            cr.execute(sql, params)
            return cr.fetchone() if "RETURNING" in sql else None

    def _mon_start(self):
        try:
            row = self._mon_write(
                "INSERT INTO cron_monitor_run (cron_id, start, state, create_uid, write_uid, create_date, write_date) "
                "VALUES (%s, now() at time zone 'UTC', 'running', %s, %s, now() at time zone 'UTC', "
                "now() at time zone 'UTC') RETURNING id", (self.id, self.env.uid, self.env.uid))
            return row and row[0]
        except Exception:  # noqa: BLE001 - monitoring must never break the job
            _logger.exception("Scheduled Action Monitor: could not log the start of %s", self.id)
            return None

    def _mon_end(self, run_id, state, started, error=None, tb=None):
        if not run_id:
            return
        try:
            self._mon_write(
                "UPDATE cron_monitor_run SET finish = now() at time zone 'UTC', duration = %s, state = %s, "
                "error = %s, traceback = %s, write_date = now() at time zone 'UTC' WHERE id = %s",
                (round(time.monotonic() - started, 1), state, (error or "")[:250] or None, tb, run_id))
        except Exception:  # noqa: BLE001
            _logger.exception("Scheduled Action Monitor: could not log the end of %s", self.id)

    def _callback(self, cron_name, server_action_id):
        run_id = self._mon_start()
        started = time.monotonic()
        try:
            res = super()._callback(cron_name, server_action_id)
        except Exception as e:
            first = (str(e).strip().splitlines() or [type(e).__name__])[0]
            self._mon_end(run_id, "failed", started, f"{type(e).__name__}: {first}", traceback.format_exc())
            raise
        self._mon_end(run_id, "done", started)
        return res

    # ------------------------------------------------------------------ Odoo switched it off
    def _notify_admin(self, message):
        super()._notify_admin(message)
        try:
            match = re.search(r"\((\d+)\)", message or "")
            cron = self.sudo().with_context(active_test=False).browse(int(match.group(1))) if match else self.browse()
            if not cron.exists():
                return
            Alert = self.env["cron.monitor.alert"].sudo()
            if "deactivated" in message:
                Alert._raise("deactivated", cron, self.env._("Switched off by Odoo: %s", cron.cron_name),
                             self.env._("Odoo switched %(name)s off after 5 failures over 7 days. It won't run again "
                                        "until someone fixes the error and switches it back on.", name=cron.cron_name))
            else:
                Alert._raise("failing", cron, self.env._("Failing: %s", cron.cron_name),
                             self.env._("%s is failing and Odoo will switch it off if nobody acts.", cron.cron_name))
        except Exception:  # noqa: BLE001
            _logger.exception("Scheduled Action Monitor: could not record the notification")

    # ------------------------------------------------------------------ health
    def _mon_statuses(self):
        company = self.env["cron.monitor.alert"]._mon_company()
        now = fields.Datetime.now()
        Run = self.env["cron.monitor.run"].sudo()
        last = {}
        for run in Run.search([("cron_id", "in", self.ids)], order="start desc, id desc"):
            last.setdefault(run.cron_id.id, run)
        open_alerts = self.env["cron.monitor.alert"].sudo().search(
            [("state", "=", "open"), ("cron_id", "in", self.ids)])
        deactivated = open_alerts.filtered(lambda a: a.kind == "deactivated").cron_id
        result = {}
        for cron in self:
            run = last.get(cron.id)
            late_by = False
            if not cron.active:
                status = "deactivated" if cron in deactivated else "off"
            elif run and run.state == "running" and run.start < now - timedelta(minutes=company.mon_stuck_minutes):
                status = "stuck"
            elif cron.failure_count >= max(company.mon_failures, 1):
                status = "failing"
            elif cron.nextcall and cron.nextcall < now - timedelta(minutes=company.mon_late_minutes):
                status = "late"
                late_by = fmt_minutes((now - cron.nextcall).total_seconds() / 60.0)
            elif not cron.lastcall and not run:
                status = "never"
            else:
                status = "ok"
            result[cron.id] = dict(
                mon_status=status, mon_late_by=late_by,
                mon_last_state=run.state if run else False, mon_last_start=run.start if run else False,
                mon_last_duration=run.duration if run else 0.0,
                mon_last_error=(run.error if run and run.state == "failed" else False),
                mon_alert_count=len(open_alerts.filtered(lambda a, c=cron: a.cron_id == c)))
        return result

    @api.depends("active", "failure_count", "nextcall", "lastcall")
    def _compute_mon(self):
        data = self._mon_statuses()
        for cron in self:
            cron.update(data[cron.id])

    def _search_mon_status(self, operator, value):
        crons = self.sudo().with_context(active_test=False).search([])
        statuses = crons._mon_statuses()
        values = [value] if isinstance(value, str) or not value else list(value)
        if operator in ("=", "in"):
            ids = [cid for cid, d in statuses.items() if d["mon_status"] in values]
        elif operator in ("!=", "not in"):
            ids = [cid for cid, d in statuses.items() if d["mon_status"] not in values]
        else:
            return NotImplemented
        return [("id", "in", ids)]

    def action_mon_runs(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("octaverse_cron_monitor.action_cron_monitor_run")
        action["domain"] = [("cron_id", "=", self.id)]
        action["name"] = self.env._("Runs: %s", self.cron_name)
        return action
