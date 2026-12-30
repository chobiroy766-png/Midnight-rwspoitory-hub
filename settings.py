import json
import re

import config

KEY = "settings"


def _sid(value) -> str | None:
    return str(value) if value else None


def _iid(value) -> int:
    return int(value) if value not in (None, "") else 0


def _growth_snapshot() -> dict:
    from utils import growth as G
    out = {"invites": config.INVITES_ENABLED, "bump": config.BUMP_ENABLED, "channel_id": _sid(config.GROWTH_CHANNEL_ID),
           "invite_channel_id": _sid(config.INVITE_CHANNEL_ID), "bump_ping_role_id": _sid(config.BUMP_PING_ROLE_ID)}
    for key, (attr, _, _) in G.SETTINGS.items():
        out[key] = getattr(G, attr)
    return out


def _rush_snapshot() -> dict:
    from utils import rush as R
    out = {"enabled": R.ENABLED}
    for key, (attr, _, _) in R.SETTINGS.items():
        out[key] = getattr(R, attr)
    return out


def _xmas_snapshot() -> dict:
    from utils import xmas as X
    out = {"channel_id": _sid(config.XMAS_CHANNEL_ID), "drop_channel_id": _sid(config.XMAS_DROP_CHANNEL_ID),
           "elf_role_id": _sid(config.XMAS_ELF_ROLE_ID), "deer_role_id": _sid(config.XMAS_DEER_ROLE_ID), "top_role_id": _sid(config.XMAS_TOP_ROLE_ID)}
    for key, (attr, _, _) in X.SETTINGS.items():
        out[key] = getattr(X, attr)
    return out


def _boss_snapshot() -> dict:
    from utils import boss as B
    out = {"channel_id": _sid(config.BOSS_CHANNEL_ID), "ping_role_id": _sid(config.BOSS_PING_ROLE_ID)}
    for key, (attr, _, _) in B.SETTINGS.items():
        out[key] = getattr(B, attr)
    return out


def snapshot(icon_urls: dict[str, str | None] | None = None) -> dict:
    icon_urls = icon_urls or {}
    return {
        "message_cooldown": config.MESSAGE_COOLDOWN,
        "first_ticket_free": config.FIRST_TICKET_FREE,
        "tag_bypass": config.TAG_BYPASS,
        "loyalist": {"messages": config.LOYALIST_MESSAGES, "role_id": _sid(config.LOYALIST_ROLE_ID)},
        "admin_call": {"min_age": config.ADMIN_CALL_MIN_AGE, "cooldown": config.ADMIN_CALL_COOLDOWN},
        "fun": {"word_game": config.WORD_GAME, "word_channel_id": _sid(config.WORD_CHANNEL_ID), "word_interval": config.WORD_INTERVAL,
                "word_seconds": config.WORD_SECONDS, "word_rounds": config.WORD_ROUNDS, "word_ping_role_id": _sid(config.WORD_PING_ROLE_ID), "chests": config.CHEST_ENABLED, "chest_every": config.CHEST_EVERY, "chest_channel_id": _sid(config.CHEST_CHANNEL_ID), "chest_earn_channel_id": _sid(config.CHEST_EARN_CHANNEL_ID), "daily": config.DAILY_ENABLED, "achievements": config.ACHIEVEMENTS_ENABLED, "birthdays": config.BIRTHDAY_ENABLED,
                "birthday_channel_id": _sid(config.BIRTHDAY_CHANNEL_ID), "birthday_hour": config.BIRTHDAY_HOUR,
                "suggestions": config.SUGGEST_ENABLED, "suggest_channel_id": _sid(config.SUGGEST_CHANNEL_ID)},
        "engage": {"giveaways": config.GIVEAWAYS_ENABLED, "ping_roles": config.PING_ROLES_ENABLED,
                   "ping_role_ids": {code: _sid(config.PING_ROLES.get(code)) for code in config.GAMES},
                   "levelup": config.LEVELUP_ENABLED, "levelup_channel_id": _sid(config.LEVELUP_CHANNEL_ID),
                   "counting": config.COUNTING_ENABLED, "counting_channel_id": _sid(config.COUNTING_CHANNEL_ID),
                   "welcome": config.WELCOME_ENABLED, "welcome_channel_id": _sid(config.WELCOME_CHANNEL_ID), "welcome_dm": config.WELCOME_DM,
                   "welcome_message": config.WELCOME_MESSAGE},
        "boss": _boss_snapshot(),
        "growth": _growth_snapshot(),
        "rush": _rush_snapshot(),
        "xmas": _xmas_snapshot(),
        "max_runs": config.MAX_RUNS,
        "close_delay": config.CLOSE_DELAY,
        "limits": {
            "max_active_tickets": config.MAX_ACTIVE_TICKETS,
            "long_wait_minutes": config.LONG_WAIT_MINUTES,
            "vouch_reminder_minutes": config.VOUCH_REMINDER_MINUTES,
            "transcript_keep_days": config.TRANSCRIPT_KEEP_DAYS,
        },
        "tickets": {"paused": config.TICKETS_PAUSED, "pause_reason": config.PAUSE_REASON},
        "notifications": {"claimed": config.NOTIFY_CLAIMED, "finished": config.NOTIFY_FINISHED, "next_in_queue": config.NOTIFY_NEXT, "ready": config.NOTIFY_READY},
        "community": {"weekly_report": config.WEEKLY_REPORT, "milestones": config.MILESTONES_ENABLED,
                      "weekly_report_day": config.WEEKLY_REPORT_DAY, "weekly_report_hour": config.WEEKLY_REPORT_HOUR},
        "loa": {"require_approval": config.LOA_REQUIRE_APPROVAL, "max_days": config.LOA_MAX_DAYS},
        "extras": {"transcript_dm": config.TRANSCRIPT_DM, "raffle_prize": config.RAFFLE_PRIZE, "helper_of_month": config.HOTM_ENABLED,
                   "wait_time": config.ETA_ENABLED, "favorite": config.FAVORITE_ENABLED, "notify": config.NOTIFY_ENABLED,
                   "loyalty": config.LOYALTY_ENABLED, "raffle": config.RAFFLE_ENABLED, "hotm_hour": config.HOTM_HOUR},
        "loyalty_steps": dict(config.LOYALTY_STEPS),
        "level_roles": {k: _sid(v) for k, v in config.LEVEL_ROLES.items()},
        "carrier_levels": {"enabled": config.CARRIER_LEVELS_ENABLED, "steps": dict(config.CARRIER_STEPS),
                           "roles": {k: _sid(v) for k, v in config.CARRIER_ROLES.items()}},
        "bot_profile": {"status": list(config.BOT_STATUS), "bio": config.BOT_BIO},
        "ai": {"configured": bool(config.GEMINI_API_KEY), "enabled": config.AI_ENABLED, "always": config.AI_ALWAYS, "model": config.AI_MODEL, "name": config.AI_NAME,
               "reply_delay": config.AI_REPLY_DELAY, "greet_minutes": config.AI_GREET_MINUTES, "max_replies": config.AI_MAX_REPLIES,
               "daily_limit": config.AI_DAILY_LIMIT, "summary": config.AI_SUMMARY, "knowledge": config.AI_KNOWLEDGE,
               "chat": config.CHAT_AI_ENABLED, "chat_channels": [str(c) for c in sorted(config.CHAT_AI_CHANNELS)]},
        "tools": {"roblox": config.ROBLOX_ENABLED, "private_servers": config.PS_ENABLED, "auto_off_duty_hours": config.AUTO_OFF_DUTY_HOURS,
                  "claim_response_minutes": config.CLAIM_RESPONSE_MINUTES, "helper_recap": config.HELPER_RECAP,
                  "helper_cards": config.HELPER_CARDS_ON_CLAIM, "ticket_links": config.TICKET_LINKS_ENABLED},
        "stats_channels": {k: (_sid(v) if k.endswith("_id") else v) for k, v in config.STATS_CHANNELS.items()},
        "milestone_steps": list(config.MILESTONE_STEPS),
        "alerts": {
            "dm_types": sorted(config.ALERT_DM_TYPES),
            "remind_minutes": config.ALERT_REMIND_MINUTES,
            "dm_user_ids": sorted(str(i) for i in config.ALERT_DM_USERS),
        },
        "auto_close": {
            "enabled": config.AUTO_CLOSE_ENABLED,
            "hours": config.AUTO_CLOSE_HOURS_SETTING,
            "warning_hours": config.AUTO_CLOSE_WARNING_HOURS,
        },
        "games": [
            {
                "code": code,
                "name": name,
                "icon_url": icon_urls.get(code),
                "color": config.GAME_COLORS.get(code, "#ED4245"),
                "helper_role_id": _sid(config.GAME_HELPER_ROLES.get(code)),
                "enabled": code not in config.DISABLED_GAMES,
                "info": config.GAME_INFO.get(code, ""),
                "queue_cap": config.GAME_QUEUE_CAPS.get(code, 0),
            }
            for code, name in config.GAMES.items()
        ],
        "channels": {
            "ticket_category_id": _sid(config.TICKET_CATEGORY_ID),
            "vouch_channel_id": _sid(config.VOUCH_CHANNEL_ID),
            "application_channel_id": _sid(config.APPLICATION_CHANNEL_ID),
            "transcript_channel_id": _sid(config.TRANSCRIPT_CHANNEL_ID),
            "commands_channel_id": _sid(config.COMMANDS_CHANNEL_ID),
            "report_channel_id": _sid(config.REPORT_CHANNEL_ID),
            "updates_channel_id": _sid(config.UPDATES_CHANNEL_ID),
            "log_channel_id": _sid(config.LOG_CHANNEL_ID),
            "status_channel_id": _sid(config.STATUS_CHANNEL_ID),
        },
        "roles": {"helper_role_id": _sid(config.HELPER_ROLE_ID), "admin_role_id": _sid(config.ADMIN_ROLE_ID),
                  "member_role_id": _sid(config.MEMBER_ROLE_ID), "updates_role_id": _sid(config.UPDATES_ROLE_ID),
                  "loa_role_id": _sid(config.LOA_ROLE_ID)},
        "branding": {"name": config.BRAND_NAME, "short_name": config.BRAND_SHORT, "color": f"#{config.BRAND_COLOR:06X}", "theme": config.THEME},
    }


def apply(patch: dict) -> None:
    def positive(value, name, low=0, high=10_000):
        if not isinstance(value, (int, float)) or not low <= value <= high:
            raise ValueError(f"{name} must be a number between {low} and {high}")
        return value

    if "message_cooldown" in patch:
        config.MESSAGE_COOLDOWN = int(positive(patch["message_cooldown"], "message_cooldown", 0, 1000))
    if fun := patch.get("fun"):
        for key, attr in (("word_game", "WORD_GAME"), ("daily", "DAILY_ENABLED"), ("achievements", "ACHIEVEMENTS_ENABLED"), ("birthdays", "BIRTHDAY_ENABLED"), ("suggestions", "SUGGEST_ENABLED"), ("chests", "CHEST_ENABLED")):
            if key in fun:
                setattr(config, attr, bool(fun[key]))
        for key, attr in (("word_channel_id", "WORD_CHANNEL_ID"), ("word_ping_role_id", "WORD_PING_ROLE_ID"), ("birthday_channel_id", "BIRTHDAY_CHANNEL_ID"), ("suggest_channel_id", "SUGGEST_CHANNEL_ID"), ("chest_channel_id", "CHEST_CHANNEL_ID"), ("chest_earn_channel_id", "CHEST_EARN_CHANNEL_ID")):
            if key in fun:
                setattr(config, attr, _iid(fun[key]))
        if "word_interval" in fun:
            config.WORD_INTERVAL = int(positive(fun["word_interval"], "fun.word_interval", 0, 1440))
        if "chest_every" in fun:
            config.CHEST_EVERY = int(positive(fun["chest_every"], "fun.chest_every", 1, 1000))
        if "word_rounds" in fun:
            config.WORD_ROUNDS = int(positive(fun["word_rounds"], "fun.word_rounds", 1, 5))
        if "word_seconds" in fun:
            config.WORD_SECONDS = int(positive(fun["word_seconds"], "fun.word_seconds", 10, 180))
        if "birthday_hour" in fun:
            config.BIRTHDAY_HOUR = int(positive(fun["birthday_hour"], "fun.birthday_hour", 0, 23))
    if call := patch.get("admin_call"):
        if "min_age" in call:
            config.ADMIN_CALL_MIN_AGE = int(positive(call["min_age"], "admin_call.min_age", 0, 1440))
        if "cooldown" in call:
            config.ADMIN_CALL_COOLDOWN = int(positive(call["cooldown"], "admin_call.cooldown", 1, 1440))
    if eng := patch.get("engage"):
        for key, attr in (("giveaways", "GIVEAWAYS_ENABLED"), ("ping_roles", "PING_ROLES_ENABLED"), ("levelup", "LEVELUP_ENABLED"),
                          ("counting", "COUNTING_ENABLED"), ("welcome", "WELCOME_ENABLED"), ("welcome_dm", "WELCOME_DM")):
            if key in eng:
                setattr(config, attr, bool(eng[key]))
        for key, attr in (("levelup_channel_id", "LEVELUP_CHANNEL_ID"), ("counting_channel_id", "COUNTING_CHANNEL_ID"), ("welcome_channel_id", "WELCOME_CHANNEL_ID")):
            if key in eng:
                setattr(config, attr, _iid(eng[key]))
        if "ping_role_ids" in eng:
            roles = eng["ping_role_ids"]
            if not isinstance(roles, dict) or set(roles) - set(config.GAMES):
                raise ValueError("engage.ping_role_ids has an unknown game")
            config.PING_ROLES = {**config.PING_ROLES, **{k: _iid(v) for k, v in roles.items()}}
        if "welcome_message" in eng:
            text = str(eng["welcome_message"] or "").strip()
            if len(text) > 1500:
                raise ValueError("The welcome message can have at most 1500 characters")
            config.WELCOME_MESSAGE = text
    if growth := patch.get("growth"):
        from utils import growth as G
        for key, attr in (("invites", "INVITES_ENABLED"), ("bump", "BUMP_ENABLED")):
            if key in growth:
                setattr(config, attr, bool(growth[key]))
        for key, attr in (("channel_id", "GROWTH_CHANNEL_ID"), ("invite_channel_id", "INVITE_CHANNEL_ID"), ("bump_ping_role_id", "BUMP_PING_ROLE_ID")):
            if key in growth:
                setattr(config, attr, _iid(growth[key]))
        for key, (attr, low, high) in G.SETTINGS.items():
            if key in growth:
                setattr(G, attr, int(positive(growth[key], f"growth.{key}", low, high)))
    if xm := patch.get("xmas"):
        from utils import xmas as X
        for key, attr in (("channel_id", "XMAS_CHANNEL_ID"), ("drop_channel_id", "XMAS_DROP_CHANNEL_ID"), ("elf_role_id", "XMAS_ELF_ROLE_ID"),
                          ("deer_role_id", "XMAS_DEER_ROLE_ID"), ("top_role_id", "XMAS_TOP_ROLE_ID")):
            if key in xm:
                setattr(config, attr, _iid(xm[key]))
        for key, (attr, low, high) in X.SETTINGS.items():
            if key in xm:
                setattr(X, attr, int(positive(xm[key], f"xmas.{key}", low, high)))
    if rush := patch.get("rush"):
        from utils import rush as R
        if "enabled" in rush:
            R.ENABLED = bool(rush["enabled"])
        for key, (attr, low, high) in R.SETTINGS.items():
            if key in rush:
                setattr(R, attr, int(positive(rush[key], f"rush.{key}", low, high)))
    if boss := patch.get("boss"):
        from utils import boss as B
        for key, attr in (("channel_id", "BOSS_CHANNEL_ID"), ("ping_role_id", "BOSS_PING_ROLE_ID")):
            if key in boss:
                setattr(config, attr, _iid(boss[key]))
        for key, (attr, low, high) in B.SETTINGS.items():
            if key in boss:
                value = positive(boss[key], f"boss.{key}", low, high)
                setattr(B, attr, value if isinstance(getattr(B, attr), float) or key in ("days", "big_share") else int(value))
    if "tag_bypass" in patch:
        config.TAG_BYPASS = bool(patch["tag_bypass"])
    if loyal := patch.get("loyalist"):
        if "messages" in loyal:
            config.LOYALIST_MESSAGES = int(positive(loyal["messages"], "loyalist.messages", 0, 1000))
        if "role_id" in loyal:
            config.LOYALIST_ROLE_ID = _iid(loyal["role_id"])
    if "first_ticket_free" in patch:
        config.FIRST_TICKET_FREE = bool(patch["first_ticket_free"])
    if "max_runs" in patch:
        config.MAX_RUNS = int(positive(patch["max_runs"], "max_runs", 1, 999))
    if "close_delay" in patch:
        config.CLOSE_DELAY = int(positive(patch["close_delay"], "close_delay", 0, 300))
    if auto := patch.get("auto_close"):
        if "enabled" in auto:
            config.AUTO_CLOSE_ENABLED = bool(auto["enabled"])
        if "hours" in auto:
            config.AUTO_CLOSE_HOURS_SETTING = float(positive(auto["hours"], "auto_close.hours", 1, 24 * 30))
        if "warning_hours" in auto:
            config.AUTO_CLOSE_WARNING_HOURS = float(positive(auto["warning_hours"], "auto_close.warning_hours", 0, 24 * 7))
        config.AUTO_CLOSE_HOURS = config.AUTO_CLOSE_HOURS_SETTING if config.AUTO_CLOSE_ENABLED else 0
    if games := patch.get("games"):
        for game in games:
            code = game.get("code")
            if code not in config.GAMES:
                raise ValueError(f"unknown game {code!r}")
            if name := (game.get("name") or "").strip():
                config.GAMES[code] = name[:60]
            if "helper_role_id" in game:
                config.GAME_HELPER_ROLES[code] = _iid(game["helper_role_id"])
            if "color" in game and isinstance(game["color"], str) and game["color"].startswith("#"):
                config.GAME_COLORS[code] = game["color"][:7]
            if "enabled" in game:
                (config.DISABLED_GAMES.discard if game["enabled"] else config.DISABLED_GAMES.add)(code)
            if "info" in game:
                config.GAME_INFO[code] = str(game["info"] or "").strip()[:500]
            if "queue_cap" in game:
                config.GAME_QUEUE_CAPS[code] = int(positive(game["queue_cap"], f"{code}.queue_cap", 0, 100))
    if channels := patch.get("channels"):
        for key, attr in (("ticket_category_id", "TICKET_CATEGORY_ID"), ("vouch_channel_id", "VOUCH_CHANNEL_ID"),
                          ("application_channel_id", "APPLICATION_CHANNEL_ID"), ("transcript_channel_id", "TRANSCRIPT_CHANNEL_ID"),
                          ("commands_channel_id", "COMMANDS_CHANNEL_ID"), ("report_channel_id", "REPORT_CHANNEL_ID"),
                          ("updates_channel_id", "UPDATES_CHANNEL_ID"), ("log_channel_id", "LOG_CHANNEL_ID"),
                          ("status_channel_id", "STATUS_CHANNEL_ID")):
            if key in channels:
                setattr(config, attr, _iid(channels[key]))
    if limits := patch.get("limits"):
        for key, attr, high in (("max_active_tickets", "MAX_ACTIVE_TICKETS", 100), ("long_wait_minutes", "LONG_WAIT_MINUTES", 1440),
                                ("vouch_reminder_minutes", "VOUCH_REMINDER_MINUTES", 1440), ("transcript_keep_days", "TRANSCRIPT_KEEP_DAYS", 3650)):
            if key in limits:
                setattr(config, attr, int(positive(limits[key], f"limits.{key}", 0, high)))
    if tickets := patch.get("tickets"):
        if "paused" in tickets:
            config.TICKETS_PAUSED = bool(tickets["paused"])
        if "pause_reason" in tickets:
            config.PAUSE_REASON = str(tickets["pause_reason"] or "").strip()[:200]
    if notifications := patch.get("notifications"):
        for key, attr in (("claimed", "NOTIFY_CLAIMED"), ("finished", "NOTIFY_FINISHED"), ("next_in_queue", "NOTIFY_NEXT"), ("ready", "NOTIFY_READY")):
            if key in notifications:
                setattr(config, attr, bool(notifications[key]))
    if community := patch.get("community"):
        if "weekly_report" in community:
            config.WEEKLY_REPORT = bool(community["weekly_report"])
        if "milestones" in community:
            config.MILESTONES_ENABLED = bool(community["milestones"])
        if "weekly_report_day" in community:
            config.WEEKLY_REPORT_DAY = int(positive(community["weekly_report_day"], "community.weekly_report_day", 0, 6))
        if "weekly_report_hour" in community:
            config.WEEKLY_REPORT_HOUR = int(positive(community["weekly_report_hour"], "community.weekly_report_hour", 0, 23))
    if extras := patch.get("extras"):
        if "transcript_dm" in extras:
            config.TRANSCRIPT_DM = bool(extras["transcript_dm"])
        if "raffle_prize" in extras:
            config.RAFFLE_PRIZE = str(extras["raffle_prize"] or "").strip()[:120]
        if "helper_of_month" in extras:
            config.HOTM_ENABLED = bool(extras["helper_of_month"])
        for key, attr in (("wait_time", "ETA_ENABLED"), ("favorite", "FAVORITE_ENABLED"), ("notify", "NOTIFY_ENABLED"),
                          ("loyalty", "LOYALTY_ENABLED"), ("raffle", "RAFFLE_ENABLED")):
            if key in extras:
                setattr(config, attr, bool(extras[key]))
        if "hotm_hour" in extras:
            config.HOTM_HOUR = int(positive(extras["hotm_hour"], "extras.hotm_hour", 0, 23))
    if (steps := patch.get("loyalty_steps")) is not None:
        if not isinstance(steps, dict) or set(steps) - set(config.LOYALTY_STEPS):
            raise ValueError("loyalty_steps has an unknown level")
        merged = {**config.LOYALTY_STEPS, **{k: int(positive(v, f"loyalty_steps.{k}", 1, 100_000)) for k, v in steps.items()}}
        values = [merged[k] for k in ("Bronze", "Silver", "Gold", "Diamond", "Legend")]
        if values != sorted(set(values)):
            raise ValueError("Each level needs more carries than the one before")
        config.LOYALTY_STEPS = merged
    if roles := patch.get("level_roles"):
        if set(roles) - set(config.LEVEL_ROLES):
            raise ValueError("level_roles has an unknown level")
        config.LEVEL_ROLES = {**config.LEVEL_ROLES, **{k: _iid(v) for k, v in roles.items()}}
    if (carrier := patch.get("carrier_levels")) is not None:
        if not isinstance(carrier, dict):
            raise ValueError("carrier_levels must be an object")
        if "enabled" in carrier:
            config.CARRIER_LEVELS_ENABLED = bool(carrier["enabled"])
        if (steps := carrier.get("steps")) is not None:
            if not isinstance(steps, dict) or set(steps) - set(config.CARRIER_STEPS):
                raise ValueError("carrier_levels.steps has an unknown level")
            merged = {**config.CARRIER_STEPS, **{k: int(positive(v, f"carrier_levels.steps.{k}", 1, 100_000)) for k, v in steps.items()}}
            values = [merged[k] for k in ("Rookie", "Skilled", "Veteran", "Elite", "Master")]
            if values != sorted(set(values)):
                raise ValueError("Each carrier level needs more carries than the one before")
            config.CARRIER_STEPS = merged
        if croles := carrier.get("roles"):
            if not isinstance(croles, dict) or set(croles) - set(config.CARRIER_ROLES):
                raise ValueError("carrier_levels.roles has an unknown level")
            config.CARRIER_ROLES = {**config.CARRIER_ROLES, **{k: _iid(v) for k, v in croles.items()}}
    if profile := patch.get("bot_profile"):
        if "status" in profile:
            lines = profile["status"]
            if not isinstance(lines, list) or len(lines) > 10 or not all(isinstance(x, str) for x in lines):
                raise ValueError("bot_profile.status must be up to 10 lines of text")
            config.BOT_STATUS = [x.strip()[:128] for x in lines if x.strip()]
        if "bio" in profile:
            bio = str(profile["bio"] or "").strip()
            if len(bio) > 400:
                raise ValueError("The bio can have at most 400 characters")
            config.BOT_BIO = bio
    if assistant := patch.get("ai"):
        if "enabled" in assistant:
            config.AI_ENABLED = bool(assistant["enabled"])
        if "summary" in assistant:
            config.AI_SUMMARY = bool(assistant["summary"])
        if "chat" in assistant:
            config.CHAT_AI_ENABLED = bool(assistant["chat"])
        if "chat_channels" in assistant:
            channels = assistant["chat_channels"] or []
            if not isinstance(channels, list) or len(channels) > 25:
                raise ValueError("ai.chat_channels must be a list of up to 25 channels")
            config.CHAT_AI_CHANNELS = {_iid(c) for c in channels if _iid(c)}
        if "always" in assistant:
            config.AI_ALWAYS = bool(assistant["always"])
        if "model" in assistant:
            model = str(assistant["model"] or "").strip()
            if not re.fullmatch(r"[a-z0-9][a-z0-9.\-]{2,60}", model):
                raise ValueError("ai.model must look like gemini-3.5-flash-lite")
            config.AI_MODEL = model
        if "name" in assistant:
            config.AI_NAME = (str(assistant["name"] or "").strip() or "Midnight Assistant")[:40]
        if "knowledge" in assistant:
            config.AI_KNOWLEDGE = str(assistant["knowledge"] or "").strip()[:6000]
        if "reply_delay" in assistant:
            config.AI_REPLY_DELAY = int(positive(assistant["reply_delay"], "ai.reply_delay", 5, 600))
        if "greet_minutes" in assistant:
            config.AI_GREET_MINUTES = float(positive(assistant["greet_minutes"], "ai.greet_minutes", 0, 120))
        if "max_replies" in assistant:
            config.AI_MAX_REPLIES = int(positive(assistant["max_replies"], "ai.max_replies", 1, 50))
        if "daily_limit" in assistant:
            config.AI_DAILY_LIMIT = int(positive(assistant["daily_limit"], "ai.daily_limit", 0, 100_000))
    if tools := patch.get("tools"):
        if "roblox" in tools:
            config.ROBLOX_ENABLED = bool(tools["roblox"])
        if "private_servers" in tools:
            config.PS_ENABLED = bool(tools["private_servers"])
        if "helper_recap" in tools:
            config.HELPER_RECAP = bool(tools["helper_recap"])
        if "helper_cards" in tools:
            config.HELPER_CARDS_ON_CLAIM = bool(tools["helper_cards"])
        if "ticket_links" in tools:
            config.TICKET_LINKS_ENABLED = bool(tools["ticket_links"])
        if "auto_off_duty_hours" in tools:
            config.AUTO_OFF_DUTY_HOURS = float(positive(tools["auto_off_duty_hours"], "tools.auto_off_duty_hours", 0, 72))
        if "claim_response_minutes" in tools:
            config.CLAIM_RESPONSE_MINUTES = int(positive(tools["claim_response_minutes"], "tools.claim_response_minutes", 0, 240))
    if stats := patch.get("stats_channels"):
        if set(stats) - set(config.STATS_CHANNELS):
            raise ValueError("stats_channels has an unknown key")
        for key, value in stats.items():
            if key.endswith("_id"):
                config.STATS_CHANNELS[key] = _iid(value)
            else:
                text = str(value or "").strip()[:90]
                if text and "{count}" not in text:
                    raise ValueError("Each stats channel name needs {count} in it")
                config.STATS_CHANNELS[key] = text or config.STATS_CHANNELS[key]
    if (steps := patch.get("milestone_steps")) is not None:
        if not isinstance(steps, list) or not steps or len(steps) > 20:
            raise ValueError("milestone_steps must be a list of 1 to 20 numbers")
        config.MILESTONE_STEPS = sorted({int(positive(v, "milestone_steps", 1, 100_000)) for v in steps})
    if loa := patch.get("loa"):
        if "require_approval" in loa:
            config.LOA_REQUIRE_APPROVAL = bool(loa["require_approval"])
        if "max_days" in loa:
            config.LOA_MAX_DAYS = int(positive(loa["max_days"], "loa.max_days", 1, 365))
    if alerts := patch.get("alerts"):
        if "dm_types" in alerts:
            allowed = {"admin_call", "long_wait", "auto_close_soon", "transcript_failed", "report", "loa"}
            if not isinstance(alerts["dm_types"], list) or not set(alerts["dm_types"]) <= allowed:
                raise ValueError("alerts.dm_types has an unknown alert type")
            config.ALERT_DM_TYPES = set(alerts["dm_types"])
        if "dm_user_ids" in alerts:
            ids = alerts["dm_user_ids"]
            if not isinstance(ids, list) or not all(str(i).isdigit() for i in ids):
                raise ValueError("alerts.dm_user_ids must be a list of user IDs")
            config.ALERT_DM_USERS = {int(i) for i in ids}
        if "remind_minutes" in alerts:
            config.ALERT_REMIND_MINUTES = int(positive(alerts["remind_minutes"], "alerts.remind_minutes", 0, 1440))
    if roles := patch.get("roles"):
        if "helper_role_id" in roles:
            config.HELPER_ROLE_ID = _iid(roles["helper_role_id"])
        if "admin_role_id" in roles:
            config.ADMIN_ROLE_ID = _iid(roles["admin_role_id"])
        if "member_role_id" in roles:
            config.MEMBER_ROLE_ID = _iid(roles["member_role_id"])
        if "updates_role_id" in roles:
            config.UPDATES_ROLE_ID = _iid(roles["updates_role_id"])
        if "loa_role_id" in roles:
            config.LOA_ROLE_ID = _iid(roles["loa_role_id"])
    if branding := patch.get("branding"):
        if name := (branding.get("name") or "").strip():
            config.BRAND_NAME = name[:40]
        if short := (branding.get("short_name") or "").strip():
            config.BRAND_SHORT = short[:8]
        if "theme" in branding:
            from utils import theme
            if branding["theme"] not in theme.MODES:
                raise ValueError("branding.theme must be auto, christmas or off")
            config.THEME = branding["theme"]
        if color := branding.get("color"):
            try:
                config.BRAND_COLOR = int(str(color).lstrip("#")[:6], 16)
            except ValueError:
                raise ValueError("branding.color must be a hex color like #ED4245") from None


def merge(stored: dict, patch: dict) -> dict:
    result = dict(stored)
    for key, value in patch.items():
        if key == "milestone_steps":
            result[key] = value
        elif key == "games":
            games = {g["code"]: g for g in result.get("games", [])}
            for game in value:
                games[game["code"]] = {**games.get(game["code"], {}), **game}
            result["games"] = list(games.values())
        elif isinstance(value, dict):
            result[key] = {**result.get(key, {}), **value}
        else:
            result[key] = value
    return result


async def load(db) -> None:
    raw = await db.get_value(KEY)
    if raw:
        try:
            apply(json.loads(raw))
        except (ValueError, TypeError, KeyError):
            pass


async def save(db, patch: dict) -> None:
    apply(patch)
    stored = json.loads(await db.get_value(KEY) or "{}")
    await db.set_value(KEY, json.dumps(merge(stored, patch)))
