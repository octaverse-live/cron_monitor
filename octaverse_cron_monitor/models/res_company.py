from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    mon_late_minutes = fields.Integer(string="Late after (minutes)", default=60,
                                      help="An active scheduled action whose next run is this far in the past is late.")
    mon_stuck_minutes = fields.Integer(string="Stuck after (minutes)", default=60,
                                       help="A run still going after this long is stuck.")
    mon_failures = fields.Integer(string="Alert after failures", default=1,
                                  help="Consecutive failures before an alert.")
    mon_mail_backlog_minutes = fields.Integer(string="Email backlog after (minutes)", default=30)
    mon_mail_backlog_count = fields.Integer(string="Email backlog size", default=20)
    mon_check_mail = fields.Boolean(string="Watch the email queue", default=True)
    mon_user_ids = fields.Many2many("res.users", "res_company_cron_monitor_user_rel", "company_id", "user_id",
                                    string="Alert by email", domain=[("share", "=", False)])
    mon_channel_id = fields.Many2one("discuss.channel", string="Alert in Discuss channel",
                                     domain=[("channel_type", "=", "channel")])
    mon_remind_hours = fields.Integer(string="Remind every (hours)", default=24,
                                      help="Repeat the alert while the problem lasts. 0: never.")
    mon_keep_days = fields.Integer(string="Keep the run log (days)", default=30)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    mon_late_minutes = fields.Integer(related="company_id.mon_late_minutes", readonly=False)
    mon_stuck_minutes = fields.Integer(related="company_id.mon_stuck_minutes", readonly=False)
    mon_failures = fields.Integer(related="company_id.mon_failures", readonly=False)
    mon_mail_backlog_minutes = fields.Integer(related="company_id.mon_mail_backlog_minutes", readonly=False)
    mon_mail_backlog_count = fields.Integer(related="company_id.mon_mail_backlog_count", readonly=False)
    mon_check_mail = fields.Boolean(related="company_id.mon_check_mail", readonly=False)
    mon_user_ids = fields.Many2many(related="company_id.mon_user_ids", readonly=False)
    mon_channel_id = fields.Many2one(related="company_id.mon_channel_id", readonly=False)
    mon_remind_hours = fields.Integer(related="company_id.mon_remind_hours", readonly=False)
    mon_keep_days = fields.Integer(related="company_id.mon_keep_days", readonly=False)
