import discord
from discord import app_commands

import config


def _has_role(member: discord.abc.User, role_id: int) -> bool:
    return bool(role_id) and isinstance(member, discord.Member) and member.get_role(role_id) is not None


def is_admin(member: discord.abc.User) -> bool:
    if not isinstance(member, discord.Member):
        return False
    return member.guild_permissions.administrator or _has_role(member, config.ADMIN_ROLE_ID)


def is_support(member: discord.abc.User) -> bool:
    return (is_admin(member) or _has_role(member, config.HELPER_SUPPORT_ROLE_ID)
            or _has_role(member, config.HELPER_LEAD_ROLE_ID))


def is_management(member: discord.abc.User) -> bool:
    return _has_role(member, config.MANAGEMENT_ROLE_ID)


def is_chest_owner(member: discord.abc.User) -> bool:
    return member.id == config.CHEST_OWNER_ID or _has_role(member, config.CHEST_OWNER_ROLE_ID)


def is_member(member: discord.abc.User) -> bool:
    return not config.MEMBER_ROLE_ID or _has_role(member, config.MEMBER_ROLE_ID)


def helper_games(member: discord.abc.User) -> list[str]:
    return [code for code, role_id in config.GAME_HELPER_ROLES.items() if _has_role(member, role_id)]


def wears_tag(member: discord.abc.User | None) -> bool:
    tag = getattr(member, "primary_guild", None)
    return bool(tag and tag.identity_enabled and tag.id == config.GUILD_ID)


def is_loyalist(member: discord.abc.User | None) -> bool:
    return _has_role(member, config.LOYALIST_ROLE_ID) or (config.TAG_BYPASS and wears_tag(member))


def skips_messages(member: discord.abc.User | None) -> bool:
    return bool(getattr(member, "premium_since", None))


def message_requirement(member: discord.abc.User | None) -> int:
    if skips_messages(member):
        return 0
    from utils import xmas
    if member is not None and xmas.has_perk(member.id):
        return 0
    if is_loyalist(member):
        return min(config.LOYALIST_MESSAGES, config.MESSAGE_COOLDOWN)
    return config.MESSAGE_COOLDOWN


def is_helper(member: discord.abc.User) -> bool:
    return is_admin(member) or _has_role(member, config.HELPER_ROLE_ID) or bool(helper_games(member))


def is_game_helper(member: discord.abc.User, game: str) -> bool:
    return (is_admin(member) or _has_role(member, config.HELPER_ROLE_ID)
            or _has_role(member, config.GAME_HELPER_ROLES.get(game, 0)))


def claimable_games(member: discord.abc.User) -> list[str]:
    if is_admin(member) or _has_role(member, config.HELPER_ROLE_ID):
        return list(config.GAMES)
    return helper_games(member)


def blacklist_message(entry, action: str) -> str:
    until = f" until <t:{entry['expires_at']}:f>" if entry["expires_at"] else ""
    return f"You're blocked from {action}{until}. Reason: {entry['reason']}"


def commands_channel():
    async def predicate(interaction: discord.Interaction) -> bool:
        if not config.COMMANDS_CHANNEL_ID or interaction.channel_id == config.COMMANDS_CHANNEL_ID or is_admin(interaction.user):
            return True
        raise app_commands.CheckFailure(f"Please use this command in <#{config.COMMANDS_CHANNEL_ID}>.")

    return app_commands.check(predicate)


def support_only():
    async def predicate(interaction: discord.Interaction) -> bool:
        if is_support(interaction.user):
            return True
        raise app_commands.CheckFailure("This command is for admins and helper support staff.")

    return app_commands.check(predicate)


def admin_only():
    async def predicate(interaction: discord.Interaction) -> bool:
        if is_admin(interaction.user):
            return True
        raise app_commands.CheckFailure("This command is for admins only.")

    return app_commands.check(predicate)
