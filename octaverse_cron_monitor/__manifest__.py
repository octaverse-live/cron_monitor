{
    "name": "Octaverse Scheduled Action Monitor",
    "summary": "Know when a scheduled action is late, failing, stuck or switched off by Odoo, and when emails fail "
    "or pile up, with alerts by email and Discuss, a health dashboard and a run log",
    "version": "20.0.1.0.0",
    "category": "Productivity/Administration",
    "license": "LGPL-3",
    "author": "Octaverse",
    "maintainer": "Octaverse",
    "website": "https://octaverse.live/knowledge-hub/odoo-scheduled-action-cron-monitoring",
    "support": "support@octaverse.live",
    "depends": ["mail"],
    "data": [
        "security/ir.access.csv",
        "data/ir_cron.xml",
        "views/cron_monitor_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "assets": {"web.assets_backend": ["octaverse_cron_monitor/static/src/scss/cron_monitor.scss"]},
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": True,
}
