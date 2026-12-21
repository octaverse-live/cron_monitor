from datetime import timedelta

from unittest.mock import patch

from odoo import fields
from odoo.addons.base.models.ir_cron import IrCron as BaseIrCron
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCronMonitor(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Alert = cls.env["cron.monitor.alert"]
        cls.company = cls.Alert._mon_company()
        cls.admin = cls.env.ref("base.user_admin")
        cls.company.write({"mon_failures": 1, "mon_late_minutes": 60, "mon_stuck_minutes": 60,
                           "mon_mail_backlog_minutes": 30, "mon_mail_backlog_count": 2, "mon_check_mail": True,
                           "mon_user_ids": [(6, 0, cls.admin.ids)], "mon_remind_hours": 24, "mon_channel_id": False})
        # keep the database's own crons out of the way
        cls.env["ir.cron"].search([]).write({"nextcall": fields.Datetime.now() + timedelta(hours=1), "failure_count": 0})
        cls.cron = cls.env["ir.cron"].create({
            "name": "MON Nightly import", "model_id": cls.env.ref("base.model_res_partner").id, "state": "code",
            "code": "model.search([], limit=1)", "interval_number": 1, "interval_type": "days",
            "nextcall": fields.Datetime.now() + timedelta(hours=2)})

    def open_alerts(self, kind):
        return self.Alert.search([("kind", "=", kind), ("state", "=", "open")])

    def test_failing_alert_dedupe_and_resolve(self):
        self.cron.write({"failure_count": 2, "first_failure_date": fields.Datetime.now() - timedelta(days=1)})
        self.Alert._check_crons()
        alert = self.open_alerts("failing").filtered(lambda a: a.cron_id == self.cron)
        self.assertEqual(len(alert), 1)
        self.assertIn("failed 2 time(s)", alert.message)
        self.assertTrue(alert.message_ids.filtered(lambda m: self.admin.partner_id in m.partner_ids))
        self.Alert._check_crons()
        self.assertEqual(len(self.open_alerts("failing").filtered(lambda a: a.cron_id == self.cron)), 1)
        self.assertEqual(alert.times_seen, 2)
        self.assertEqual(self.cron.mon_status, "failing")
        self.cron.write({"failure_count": 0, "first_failure_date": False})
        self.Alert._check_crons()
        self.assertEqual(alert.state, "resolved")
        self.assertEqual(self.cron.mon_status, "never")

    def test_failing_shows_last_error(self):
        run = self.env["cron.monitor.run"].create({"cron_id": self.cron.id, "start": fields.Datetime.now(),
                                                   "state": "failed", "error": "KeyError: 'x_import_path'"})
        self.cron.failure_count = 1
        self.Alert._check_crons()
        self.assertIn("x_import_path", self.open_alerts("failing").filtered(lambda a: a.cron_id == self.cron).message)
        self.assertEqual(self.cron.mon_last_error, run.error)

    def test_late(self):
        self.cron.nextcall = fields.Datetime.now() - timedelta(hours=3)
        self.Alert._check_crons()
        self.assertTrue(self.open_alerts("late").filtered(lambda a: a.cron_id == self.cron))
        self.assertEqual(self.cron.mon_status, "late")
        self.assertIn(self.cron, self.env["ir.cron"].search([("mon_status", "=", "late")]))
        self.cron.nextcall = fields.Datetime.now() + timedelta(hours=1)
        self.Alert._check_crons()
        self.assertFalse(self.open_alerts("late").filtered(lambda a: a.cron_id == self.cron))

    def test_stuck(self):
        self.env["cron.monitor.run"].create({"cron_id": self.cron.id, "state": "running",
                                             "start": fields.Datetime.now() - timedelta(hours=2)})
        self.Alert._check_crons()
        self.assertTrue(self.open_alerts("stuck").filtered(lambda a: a.cron_id == self.cron))
        self.assertEqual(self.cron.mon_status, "stuck")

    def test_switched_off_by_odoo(self):
        self.cron.active = False
        self.env["ir.cron"]._notify_admin(
            f"Cron job 'MON Nightly import' ({self.cron.id}) has been deactivated after failing 5 times.")
        alert = self.open_alerts("deactivated")
        self.assertEqual(alert.cron_id, self.cron)
        self.assertEqual(self.cron.mon_status, "deactivated")
        self.cron.active = True
        self.Alert._check_crons()
        self.assertEqual(alert.state, "resolved")

    def test_inactive_not_late(self):
        self.cron.write({"active": False, "nextcall": fields.Datetime.now() - timedelta(days=3)})
        self.Alert._check_crons()
        self.assertFalse(self.open_alerts("late").filtered(lambda a: a.cron_id == self.cron))
        self.assertEqual(self.cron.mon_status, "off")

    def test_mail_failed_and_backlog(self):
        Mail = self.env["mail.mail"]
        Mail.search([("state", "in", ("exception", "outgoing"))]).write({"state": "cancel"})
        bad = Mail.create({"subject": "Invoice", "email_to": "x@example.com", "body_html": "<p>x</p>"})
        bad.write({"state": "exception", "failure_reason": "SMTP 535 Authentication failed"})
        self.Alert._check_mail()
        alert = self.open_alerts("mail_failed")
        self.assertIn("Authentication failed", alert.message)
        bad.state = "sent"
        self.Alert._check_mail()
        self.assertEqual(alert.state, "resolved")
        mails = Mail.create([{"subject": f"Q{i}", "email_to": "y@example.com", "body_html": "<p>y</p>"} for i in range(3)])
        self.env.flush_all()
        self.env.cr.execute("UPDATE mail_mail SET create_date = %s WHERE id IN %s",
                            (fields.Datetime.now() - timedelta(hours=2), tuple(mails.ids)))
        self.Alert._check_mail()
        self.assertIn("3 email(s)", self.open_alerts("mail_backlog").message)

    def test_channel_post(self):
        channel = self.env["discuss.channel"].create({"name": "it-alerts", "channel_type": "channel"})
        self.company.mon_channel_id = channel
        self.cron.failure_count = 1
        self.Alert._check_crons()
        self.assertTrue(channel.message_ids.filtered(lambda m: "MON Nightly import" in (m.body or "")))

    def test_run_log_from_callback(self):
        with patch.object(BaseIrCron, "_callback", lambda cron, name, action: None):
            self.cron._callback(self.cron.cron_name, self.cron.ir_actions_server_id.id)
        run = self.env["cron.monitor.run"].search([("cron_id", "=", self.cron.id)])
        self.assertEqual(run.state, "done")
        self.assertTrue(run.finish)
        self.assertEqual(self.cron.mon_last_state, "done")

    def test_run_log_failure_from_callback(self):
        def boom(cron, name, action):
            raise ValueError("Import file /data/prices.csv not found")
        raised = False
        with patch.object(BaseIrCron, "_callback", boom):
            try:  # not assertRaises: it rolls back to a savepoint, and the log with it
                self.cron._callback(self.cron.cron_name, self.cron.ir_actions_server_id.id)
            except ValueError:
                raised = True
        self.assertTrue(raised)
        run = self.env["cron.monitor.run"].search([("cron_id", "=", self.cron.id)])
        run.invalidate_recordset()
        self.assertEqual(run.state, "failed")
        self.assertEqual(run.error, "ValueError: Import file /data/prices.csv not found")
        self.assertIn("Traceback", run.traceback)

    def test_failed_run_recorded(self):
        run_id = self.cron._mon_start()
        self.cron._mon_end(run_id, "failed", 0.0, "ValueError: bad file", "Traceback ...")
        run = self.env["cron.monitor.run"].browse(run_id)
        run.invalidate_recordset()
        self.assertEqual(run.state, "failed")
        self.assertEqual(run.error, "ValueError: bad file")

    def test_vacuum(self):
        old = self.env["cron.monitor.run"].create({"cron_id": self.cron.id, "state": "done",
                                                   "start": fields.Datetime.now() - timedelta(days=90)})
        self.env["cron.monitor.run"]._vacuum()
        self.assertFalse(old.exists())
