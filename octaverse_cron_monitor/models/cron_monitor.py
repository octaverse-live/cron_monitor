import logging
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

KINDS = [
    ("failing", "Failing"),
    ("late", "Late"),
    ("stuck", "Stuck"),
    ("deactivated", "Switched off by Odoo"),
    ("mail_failed", "Emails failed"),
    ("mail_backlog", "Email backlog"),
]


def fmt_minutes(minutes):
    minutes = int(round(minutes))
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    if hours < 48:
        return f"{hours} h {rest:02d} min" if rest else f"{hours} h"
    return f"{hours // 24} days"


class CronMonitorRun(models.Model):
    _name = "cron.monitor.run"
    _description = "Scheduled Action Run"
    _order = "start desc, id desc"
    _rec_name = "cron_id"

    cron_id = fields.Many2one("ir.cron", string="Scheduled Action", required=True, index=True, ondelete="cascade")
    start = fields.Datetime(required=True, index=True)
    finish = fields.Datetime()
    duration = fields.Float(string="Duration (s)", digits=(16, 1), aggregator="avg")
    state = fields.Selection([("running", "Running"), ("done", "Done"), ("failed", "Failed")], required=True,
                             index=True)
    error = fields.Char(string="Error")
    traceback = fields.Text()

    @api.model
    def _vacuum(self):
        keep = max(self.env["cron.monitor.alert"]._mon_company().mon_keep_days, 1)
        old = self.search([("start", "<", fields.Datetime.now() - timedelta(days=keep)), ("state", "!=", "running")])
        old.unlink()


class CronMonitorAlert(models.Model):
    _name = "cron.monitor.alert"
    _description = "Scheduled Action Alert"
    _inherit = ["mail.thread"]
    _order = "state desc, last_seen desc, id desc"

    name = fields.Char(required=True)
    kind = fields.Selection(KINDS, required=True, index=True)
    cron_id = fields.Many2one("ir.cron", string="Scheduled Action", index=True, ondelete="cascade")
    state = fields.Selection([("open", "Open"), ("resolved", "Resolved")], default="open", required=True,
                             index=True, tracking=True)
    message = fields.Text()
    first_seen = fields.Datetime(default=fields.Datetime.now, required=True)
    last_seen = fields.Datetime(default=fields.Datetime.now, required=True)
    resolved_on = fields.Datetime(readonly=True)
    last_notified = fields.Datetime(readonly=True)
    times_seen = fields.Integer(default=1)
    duration = fields.Char(string="Open For", compute="_compute_duration")

    def _compute_duration(self):
        now = fields.Datetime.now()
        for alert in self:
            end = alert.resolved_on or now
            alert.duration = fmt_minutes((end - alert.first_seen).total_seconds() / 60.0)

    # ------------------------------------------------------------------ settings
    @api.model
    def _mon_company(self):
        return self.env.ref("base.main_company", raise_if_not_found=False) or self.env.company

    # ------------------------------------------------------------------ open / resolve
    @api.model
    def _raise(self, kind, cron, name, message):
        """Open an alert, or refresh the open one for the same problem (no duplicates)."""
        domain = [("kind", "=", kind), ("state", "=", "open"), ("cron_id", "=", cron.id if cron else False)]
        alert = self.search(domain, limit=1)
        now = fields.Datetime.now()
        if alert:
            alert.write({"last_seen": now, "message": message, "name": name, "times_seen": alert.times_seen + 1})
            alert._notify(reminder=True)
            return alert
        alert = self.create({"kind": kind, "cron_id": cron.id if cron else False, "name": name, "message": message,
                             "first_seen": now, "last_seen": now})
        alert._notify()
        return alert

    @api.model
    def _clear(self, kind, crons=None, keep=None):
        """Resolve open alerts of a kind whose problem is gone (all but ``keep``)."""
        domain = [("kind", "=", kind), ("state", "=", "open")]
        if crons is not None:
            domain.append(("cron_id", "in", crons.ids))
        alerts = self.search(domain)
        if keep is not None:
            alerts -= keep
        alerts.action_resolve(auto=True)

    def action_resolve(self, auto=False):
        now = fields.Datetime.now()
        for alert in self.filtered(lambda a: a.state == "open"):
            alert.write({"state": "resolved", "resolved_on": now})
            body = self.env._("Resolved after %(d)s: %(name)s", d=alert.duration, name=alert.name) if auto else \
                self.env._("Marked as resolved by %(user)s: %(name)s", user=self.env.user.name, name=alert.name)
            alert.message_post(body=body)
            channel = self._mon_company().mon_channel_id
            if channel:
                channel.sudo().message_post(body=Markup("&#9989; ") + escape(body), message_type="comment",
                                            subtype_xmlid="mail.mt_comment")
        return True

    def action_open_cron(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "res_model": "ir.cron", "res_id": self.cron_id.id,
                "view_mode": "form", "target": "current"}

    # ------------------------------------------------------------------ notify
    def _notify(self, reminder=False):
        company = self._mon_company()
        now = fields.Datetime.now()
        for alert in self:
            if reminder:
                hours = company.mon_remind_hours
                if not hours or (alert.last_notified and alert.last_notified > now - timedelta(hours=hours)):
                    continue
            title = alert.name if not reminder else self.env._("Still open: %s", alert.name)
            body = Markup("<p><strong>%s</strong></p><p>%s</p>") % (title, alert.message or "")
            partners = company.mon_user_ids.partner_id
            alert.message_post(body=body, partner_ids=partners.ids, message_type="comment",
                               subtype_xmlid="mail.mt_comment",
                               email_layout_xmlid="mail.mail_notification_light")
            if company.mon_channel_id:
                company.mon_channel_id.sudo().message_post(
                    body=Markup("&#9888;&#65039; ") + body, message_type="comment", subtype_xmlid="mail.mt_comment")
            alert.last_notified = now

    # ------------------------------------------------------------------ checks
    @api.model
    def _cron_check(self):
        self._check_crons()
        company = self._mon_company()
        if company.mon_check_mail:
            self._check_mail()
        else:
            self._clear("mail_failed")
            self._clear("mail_backlog")
        self.env["cron.monitor.run"]._vacuum()

    @api.model
    def _check_crons(self, now=None):
        company = self._mon_company()
        now = now or fields.Datetime.now()
        Cron = self.env["ir.cron"].sudo().with_context(active_test=False)
        crons = Cron.search([])
        self_cron = self.env.ref("octaverse_cron_monitor.cron_monitor_check", raise_if_not_found=False)
        failing = late = stuck = Cron.browse()
        Run = self.env["cron.monitor.run"].sudo()
        running = Run.search([("state", "=", "running"),
                              ("start", "<", now - timedelta(minutes=company.mon_stuck_minutes))])
        latest_failed = {}
        for run in Run.search([("state", "=", "failed"), ("cron_id", "in", crons.ids)], order="start desc"):
            latest_failed.setdefault(run.cron_id.id, run)
        for cron in crons:
            if not cron.active:
                continue
            if cron.failure_count >= max(company.mon_failures, 1):
                failing |= cron
                run = latest_failed.get(cron.id)
                since = cron.first_failure_date
                ago = fmt_minutes((now - since).total_seconds() / 60.0) if since else False
                error = (run.error or "").rstrip(". ") if run else ""
                msg = self.env._("%(name)s has failed %(n)s time(s) in a row%(since)s.%(err)s Odoo switches a "
                                 "scheduled action off after 5 failures over 7 days.",
                                 name=cron.cron_name, n=cron.failure_count,
                                 since=self.env._(", the first %s ago", ago) if ago else "",
                                 err=self.env._(" Last error: %s.", error) if error else "")
                self._raise("failing", cron, self.env._("Failing: %s", cron.cron_name), msg)
            if cron != self_cron and cron.nextcall and cron.nextcall < now - timedelta(minutes=company.mon_late_minutes):
                late |= cron
                minutes = (now - cron.nextcall).total_seconds() / 60.0
                msg = self.env._("%(name)s should have run %(ago)s ago and hasn't. The scheduler may be stopped, "
                                 "or another job is blocking it.", name=cron.cron_name, ago=fmt_minutes(minutes))
                self._raise("late", cron, self.env._("Late: %s", cron.cron_name), msg)
        for run in running:
            cron = run.cron_id
            if cron in stuck:
                continue
            stuck |= cron
            minutes = (now - run.start).total_seconds() / 60.0
            msg = self.env._("%(name)s has been running for %(d)s.", name=cron.cron_name, d=fmt_minutes(minutes))
            self._raise("stuck", cron, self.env._("Stuck: %s", cron.cron_name), msg)
        # resolve what is fine again
        for kind, bad in (("failing", failing), ("late", late), ("stuck", stuck)):
            open_alerts = self.search([("kind", "=", kind), ("state", "=", "open")])
            open_alerts.filtered(lambda a: a.cron_id not in bad).action_resolve(auto=True)
        # a switched-off job that is active again resolves its alert
        self.search([("kind", "=", "deactivated"), ("state", "=", "open")]).filtered(
            lambda a: a.cron_id.active).action_resolve(auto=True)

    @api.model
    def _check_mail(self, now=None):
        company = self._mon_company()
        now = now or fields.Datetime.now()
        Mail = self.env["mail.mail"].sudo()
        failed = Mail.search([("state", "=", "exception")], order="write_date desc")
        if failed:
            reasons = [r for r in failed[:50].mapped("failure_reason") if r]
            top = reasons[0].strip().splitlines()[0][:200] if reasons else ""
            msg = self.env._("%(n)s email(s) failed to send.%(reason)s", n=len(failed),
                             reason=self.env._(" Latest reason: %s", top) if top else "")
            self._raise("mail_failed", None, self.env._("Emails failed: %s", len(failed)), msg)
        else:
            self._clear("mail_failed")
        limit = now - timedelta(minutes=company.mon_mail_backlog_minutes)
        backlog = Mail.search_count([("state", "=", "outgoing"), ("create_date", "<", limit)])
        if backlog >= max(company.mon_mail_backlog_count, 1):
            msg = self.env._("%(n)s email(s) have been waiting more than %(m)s to be sent. Check the outgoing mail "
                             "server and the Mail: Email Queue Manager scheduled action.",
                             n=backlog, m=fmt_minutes(company.mon_mail_backlog_minutes))
            self._raise("mail_backlog", None, self.env._("Email backlog: %s waiting", backlog), msg)
        else:
            self._clear("mail_backlog")
