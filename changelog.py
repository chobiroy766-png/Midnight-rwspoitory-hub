ENTRIES = [
    {
        "version": "2.0",
        "date": "2026-10-27",
        "title": "Update 2.0",
        "intro": "Big update is live. Here's what's new for you.",
        "sections": [
            {
                "emoji": "logo",
                "title": "Dashboard",
                "points": [
                    "You can now log in to our dashboard with Discord. You'll see the top helpers, all vouches and how many people are waiting for each game.",
                    "Under My carries you find your tickets and how many messages you still need before you can open the next one.",
                ],
            },
            {
                "emoji": "ticket",
                "title": "Tickets",
                "points": [
                    "The bot DMs you when a helper claims your ticket, when your carry is done and when you're next in the queue.",
                    "If no helper for your game is around, your ticket tells you right away so you're not left waiting without knowing why.",
                    "Type /queue to see how many people are waiting per game.",
                ],
            },
            {
                "emoji": "helper",
                "title": "Helpers",
                "points": [
                    "Helpers can now go on and off duty, so the online count actually shows who's taking carries.",
                    "Helpers get a shoutout when they hit 10, 25, 50 or 100 vouches, and every Monday we post the helpers of the week.",
                    "If something went wrong with a helper, use /report. Only the admins can see it.",
                ],
            },
            {
                "emoji": "vouch",
                "title": "Vouches",
                "points": [
                    "Vouching is a lot faster now.",
                    "Your ticket closes after you vouch, so please don't forget it.",
                    "Want to check if a vouch card is real? Use /verify with the code on the card.",
                ],
            },
            {
                "emoji": "game",
                "title": "Games",
                "points": [
                    "Anime Adventures is now available with its own helpers.",
                    "Attack on Titan Revolution has its own name and helper role again.",
                ],
            },
        ],
        "outro": "That's it for now. If something feels off, just tell us. Have fun!",
        "commands": ["/progress", "/queue", "/vouchcard", "/verify", "/leaderboard", "/stats", "/report", "/dashboard"],
    },
    {
        "version": "2.0.1",
        "date": "2026-10-27",
        "title": "Update 2.0.1",
        "intro": "Quick fix update. The bot is fully available again.",
        "sections": [
            {
                "emoji": "ticket",
                "title": "Tickets",
                "points": [
                    "Some tickets didn't get removed after closing. That's fixed, closed tickets now always disappear.",
                    "Closing a ticket with lots of screenshots is a lot smoother now.",
                    "We closed all tickets that were still open during the update. Your chat logs are saved, so nothing is lost.",
                ],
            },
            {
                "emoji": "check",
                "title": "Good to go",
                "points": [
                    "Everything is back to normal. You can open new tickets like always.",
                ],
            },
        ],
        "outro": "Thanks for your patience!",
        "commands": [],
    },
    {
        "version": "2.1",
        "date": "2026-10-28",
        "title": "Update 2.1",
        "intro": "New stuff! A bunch of things you've been asking for, plus some extras for the regulars.",
        "sections": [
            {
                "emoji": "clock",
                "title": "Wait time",
                "points": [
                    "Your ticket now shows roughly how long you'll wait, based on how fast helpers picked up tickets for that game lately.",
                    "When your ticket closes, the bot DMs you the chat log so you have it. You can also download it under My carries on the dashboard.",
                ],
            },
            {
                "emoji": "helper",
                "title": "Favorite helper",
                "points": [
                    "Got a helper you like? Use `/favorite set` and they get pinged on your next tickets when they're on duty.",
                    "Nobody online for your game? `/notify` sends you one DM as soon as a helper for it goes on duty.",
                ],
            },
            {
                "emoji": "trophy",
                "title": "Levels",
                "points": [
                    "Every finished carry counts towards your level: Bronze, Silver, Gold, Diamond and Legend. Helpers see it on your ticket.",
                    "Check yours with `/profile`, it also shows your carries, your favorite helper and your raffle entries.",
                ],
            },
            {
                "emoji": "vouch",
                "title": "Vouch raffle",
                "points": [
                    "Every vouch you leave is now one entry in the monthly raffle. More vouches, better chances.",
                    "`/raffle info` shows your entries and what you can win this month.",
                ],
            },
            {
                "emoji": "star",
                "title": "Helper of the month",
                "points": [
                    "On the 1st of every month we shout out the helper with the most vouches. They also get a badge on their profile.",
                ],
            },
        ],
        "outro": "Have fun and keep the vouches coming!",
        "commands": ["/profile", "/favorite", "/notify", "/raffle"],
    },
    {
        "version": "2.2",
        "date": "2026-10-28",
        "title": "Update 2.2",
        "intro": "Waiting for a helper just got a lot less boring.",
        "sections": [
            {
                "emoji": "ticket",
                "title": "Midnight Assistant",
                "points": [
                    "If nobody has picked up your ticket yet, our new assistant says hi and tells you where you are in the queue and roughly how long it'll take.",
                    "You can chat with it the whole time, like asking how carries work or what you need for your game. It answers in your language.",
                    "It's a bot, not a helper. It can't carry you or skip the queue, and once your helper is there it lets them take the lead.",
                ],
            },
            {
                "emoji": "info",
                "title": "Stay safe",
                "points": [
                    "The assistant will never ask for your password, Robux or account info, and neither will anyone from the team. If someone does, tell an admin right away.",
                ],
            },
        ],
        "outro": "Let us know what you think of it!",
        "commands": [],
    },
    {
        "version": "2.3",
        "date": "2026-11-04",
        "title": "Update 2.3",
        "intro": "New stuff again, and this time there's a game in it.",
        "sections": [
            {
                "emoji": "game",
                "title": "Word game",
                "points": [
                    "Every now and then the bot drops 3 or 4 letters in general, like **ERB**. Everyone in the channel plays the same round. You've got 30 seconds. Type the longest word with those letters in it, one word per message. Reverberation beats herb. Easy.",
                    "A green check means your word counts, a red X means it doesn't. Only real English words count, over 430,000 of them are in the list.",
                    "The winner gets a point for every letter. Everyone else with a real word gets 1. `/wordgame top` shows this week's ranking, and it resets every Monday. Want your own numbers? That's `/wordgame stats`.",
                ],
            },
            {
                "emoji": "user",
                "title": "Link your Roblox account",
                "points": [
                    "Run `/roblox set` with your Roblox name. Your helper sees it on the ticket and can add you right away. No more \"what's your user?\" in the chat.",
                ],
            },
            {
                "emoji": "ticket",
                "title": "Opening tickets",
                "points": [
                    "You need 15 messages before every ticket now, your first one too.",
                    "Got the Midnight server tag on your profile? You skip that, just like boosters do.",
                    "Calling an admin works 10 minutes after you open a ticket. Helpers get the first shot.",
                ],
            },
            {
                "emoji": "logo",
                "title": "New dashboard",
                "points": [
                    "Fresh design. The home page now shows the hours when helpers grab tickets fastest, so you know when to open one.",
                ],
            },
        ],
        "outro": "See you in the next round!",
        "commands": ["/wordgame top", "/wordgame stats", "/roblox set"],
    },
    {
        "version": "2.4",
        "date": "2026-11-11",
        "title": "Update 2.4",
        "intro": "New Update: I have fixed some bugs and added a few new features. Here's what changed.",
        "sections": [
            {
                "emoji": "star",
                "title": "Open more chests at once",
                "points": [
                    "Got a pile of chests saved up? You don't have to open them one by one anymore. Use `/chest open` and set `amount` to anything from 1 to 10. If you have fewer chests than that, it just opens the ones you have.",
                    "You get one animation, then a single card with everything you pulled, rarest first, with new items marked and your best pull shown big at the top. Way less clicking.",
                ],
            },
            {
                "emoji": "trophy",
                "title": "Mythic pulls are a big deal now",
                "points": [
                    "Mythics are rare. You get one in about 37 chests, so they should feel special, and now they do. When you hit one, the chest starts shaking and you get a warning before the reveal.",
                    "Then you get your own Mythic card that says if you're the first person on the server to find that item, or how many people own it. The bot reacts to it, and it gets announced in the chest channel so everyone knows what you pulled. This works with multi open too.",
                ],
            },
            {
                "emoji": "game",
                "title": "Get pinged for the word game",
                "points": [
                    "Missing word matches because you didn't see them start? When a match starts, the bot now pings the Word Game role.",
                    "Under that ping there's a button, \"Ping me for matches\". Tap it to get the role, tap it again to remove it. You can also use `/wordgame ping`. Only people who picked up the role get pinged, so nobody else gets bothered. Easy.",
                ],
            },
        ],
        "outro": "If something looks broken, let us know. Have fun!",
        "commands": ["/chest open", "/wordgame ping"],
    },
    {
        "version": "2.5",
        "date": "2026-11-11",
        "title": "Update 2.5",
        "intro": "New Update: I have added trading and a lot of new items. Here's what changed.",
        "sections": [
            {
                "emoji": "cv_trade",
                "title": "Trade your items",
                "points": [
                    "Start a trade with `/trade start` and pick who you want to trade with. They get a request and can accept or decline it.",
                    "Both of you press **Choose items**, tick what you want to give (up to 5 items) and hit Submit. The trade board shows both sides with pictures, and the bar at the bottom tells you if the trade is fair.",
                    "Happy with it? Both press **Ready**. After a 5 second countdown the items swap. If anyone changes something, Ready resets, so nobody can sneak in a switch at the last second.",
                ],
            },
            {
                "emoji": "cv_gem",
                "title": "Every item has a value now",
                "points": [
                    "An item's value depends on its rarity and on how many copies exist on the server. The fewer people have it, the more it's worth. So values move as more chests get opened.",
                    "Check any item with `/chest value`. Your collection shows what it's worth too.",
                ],
            },
            {
                "emoji": "cv_gift",
                "title": "Gifts and duplicates",
                "points": [
                    "Want to give something away? `/chest gift` sends one of your items to someone, no trade needed.",
                    "`/chest dupes` lists your duplicates, the stuff you can trade without losing anything. `/trade history` shows your last trades.",
                ],
            },
            {
                "emoji": "mx_sparkles",
                "title": "120 new items",
                "points": [
                    "All Star Tower Defense and Dungeon Quest Reborn are in the chests now. That's 70 ASTD units and 50 DQR weapons, from Common up to Mythic. Hofund and Laevateinn are the new Mythic weapons. Good luck.",
                    "That makes 338 items to collect.",
                ],
            },
        ],
        "outro": "Have fun trading, and if something looks broken, let us know!",
        "commands": ["/trade start", "/chest value", "/chest gift", "/chest dupes", "/trade history"],
        "channel": 0,
    },
    {
        "version": "2.6",
        "date": "2026-11-21",
        "title": "Update 2.6",
        "intro": "New Update: I have added collection sets and boss fights. Here's what changed.",
        "sections": [
            {
                "emoji": "set_piece",
                "title": "Collection sets",
                "points": [
                    "Your chest items now belong to sets. There are 26 of them, like Mythical Fruits and Sea Swords for Blox Fruits, The Shifters for AoTR or Hashira Blades for PS2. The other games have Starter, Elite, Legends and Mythics sets.",
                    "Own every item in a set and it's done. Simple. You get bonus chests once per set: Bronze gives 1, Silver 2, Gold 3 and Diamond 5. Sets with 8 or more items give 1 extra.",
                    "The bot checks this by itself every time you open a chest, trade or get a gift, and posts a SET COMPLETE banner with all your items. Already have a full set? Don't worry. You get the reward the next time you open, trade or get a gift.",
                    "Use `/chest sets` to see how close you are, and `/chest set` to see what's missing from one set and what those items are worth.",
                ],
            },
            {
                "emoji": "bs_boss",
                "title": "Boss fights",
                "points": [
                    "Sometimes a boss shows up. Then the whole server fights it together, and you'll want to be in on it. There are 8 of them, like the Colossal Titan, Gilgamesh, Perfect Insect and the Pirate King.",
                    "You don't need to do anything special to hit it. Every chest you open does 60 damage and every finished trade does 120 for both of you. A vouch does 500, and 650 if it's 5 stars. Helpers hit hard too: a finished carry does 400 plus 120 per run, and they get 250 for every vouch, 400 for a 5 star one.",
                    "The boss card shows its HP, the time left and the top 5 fighters, and it updates live. Below half HP it gets ENRAGED. That's when it gets fun.",
                    "Beat it in time and everyone who hit it gets chests. The top 3 get the boss item and 3 chests. If you did 2% of its HP or more you get 2 chests, everyone else gets 1. If the boss escapes, only the top 3 get 1 chest each.",
                    "Check it with `/boss view` and `/boss top`, or press **My damage** under the card.",
                ],
            },
        ],
        "outro": "Good luck, and if something looks broken, let us know!",
        "commands": ["/chest sets", "/chest set", "/boss view", "/boss top"],
        "channel": 0,
    },
    {
        "version": "2.7",
        "date": "2026-11-23",
        "title": "Update 2.7",
        "intro": "New Update: I have added invite rewards, bump rewards and a few new things for the boss. Here's what changed.",
        "sections": [
            {
                "emoji": "cv_gift",
                "title": "Invite your friends, get chests",
                "points": [
                    "Type `/invite link` and you get your own invite link. Send it to your friends.",
                    "When a friend joins with it, stays 3 days and writes 20 messages, you get **3 chests**. The bot DMs you when they join and again when you get your chests.",
                    "Only real friends count. Accounts younger than 14 days don't, and neither does someone who leaves and comes back. So no alts, sorry.",
                    "Check how your friends are doing with `/invite stats`, and see who brought the most people with `/invite top`.",
                ],
            },
            {
                "emoji": "star",
                "title": "Bump us, get a chest",
                "points": [
                    "Every time you bump the server with `/bump`, you get a chest. That pushes us up on Disboard so new people find us.",
                    "You can bump every 2 hours. The bot reminds everyone when it's time, and the fastest one gets the chest.",
                ],
            },
            {
                "emoji": "bs_hit",
                "title": "Hit the boss yourself",
                "points": [
                    "Every boss card has an **Attack** button now. You can use it every 4 hours for 80 to 160 damage, or type `/boss attack`.",
                    "Sometimes you land a crit, that's 10% of the time, and it does 3 times the damage. The whole channel sees it.",
                    "Whoever lands the last hit gets 2 extra chests and their name on the winner card.",
                    "The boss card got a glow up too. It turns red when the boss gets angry, cracks when it's almost dead, and the big moments are animated now.",
                ],
            },
        ],
        "outro": "That's all for this one. Invite your friends and have fun!",
        "commands": ["/invite link", "/invite stats", "/invite top", "/boss attack"],
    },
    {
        "version": "2.7.1",
        "date": "2026-11-25",
        "title": "Update 2.7.1",
        "intro": "New Update: I fixed a bug with `/chest open`. Some of you lost chests because of it. Sorry!",
        "sections": [
            {
                "emoji": "cross",
                "title": "What went wrong",
                "points": [
                    "Sometimes you typed `/chest open` and nothing showed up, and in our logs it looked like this: `NotFound: 404 Not Found (error code: 10062): Unknown interaction`. That happened a few times this week.",
                    "Discord gives a bot only 3 seconds to answer a command, and opening a chest took longer than that, mostly when you opened 10 at once, so Discord just cut it off.",
                    "Worst part? Your chests were already used. You never saw what you got.",
                ],
            },
            {
                "emoji": "check",
                "title": "What's fixed",
                "points": [
                    "The bot answers right away now. You see it thinking for a second, then the chest opens like always.",
                    "Lost chests to this bug? Tell a staff member and we'll give them back.",
                ],
            },
        ],
        "outro": "Thanks for telling us when stuff breaks. It helps a lot!",
        "commands": ["/chest open"],
    },
    {
        "version": "2.8",
        "date": "2026-11-25",
        "title": "Update 2.8",
        "intro": "New Update: I made tickets safer. Your Roblox private server link doesn't go in the chat anymore.",
        "sections": [
            {
                "emoji": "tl_lock",
                "title": "Your join link stays private",
                "points": [
                    "Every carry ticket has 2 new buttons now, **Add link** and **Show link**.",
                    "Whoever hosts the server taps **Add link**, pastes the Roblox link, and that's it, because the link never shows up in the chat where everyone in the ticket could read it.",
                    "The other person taps **Show link** and gets a **Join server** button. Only 2 people can open it: the customer and the helper. Nobody else.",
                    "Ticket closed? Link gone.",
                ],
            },
            {
                "emoji": "tl_eye",
                "title": "Pasted it in the chat anyway?",
                "points": [
                    "No problem. The bot removes your message in under a second and saves the link the safe way, so you don't have to do anything.",
                    "If someone who isn't in your carry posts a server link, the bot just deletes it.",
                ],
            },
            {
                "emoji": "info",
                "title": "Why we did this",
                "points": [
                    "Links in the chat end up in screenshots and ticket transcripts. Then random people join your server in the middle of a carry. Not anymore.",
                ],
            },
        ],
        "outro": "That's it for this one. Have fun with your carries!",
        "commands": [],
    },
    {
        "version": "2.9",
        "date": "2026-11-29",
        "title": "Update 2.9",
        "intro": "New Update: you can now check out any helper before your carry. Thanks joe for the idea!",
        "sections": [
            {
                "emoji": "helper",
                "title": "Look up a helper",
                "points": [
                    "Type `/view` and pick a helper. Only you see the card.",
                    "It shows their stars from 1 to 5, how many vouches and carries they have, and their last 3 vouches.",
                    "You also see when they usually help, already in your own time. So if a helper from the EU plays at 5pm, someone in the US sees 11am.",
                    "A green dot means they're on duty right now.",
                    "Want to see their team? Add a game, like `/view helper:@name game:Anime Vanguards`, or switch games in the menu under the card.",
                ],
            },
            {
                "emoji": "ticket",
                "title": "Your helper shows up in your ticket",
                "points": [
                    "When a helper claims your ticket, their card pops up with the team they use for your game. No need to ask.",
                ],
            },
            {
                "emoji": "trophy",
                "title": "For helpers",
                "points": [
                    "Fill your card so people know you. Use `/mycard team` to upload a screenshot of your team for each game, and `/mycard hours` to set when you usually help.",
                    "There are also carrier levels now. Every carry you finish counts, and you go from **Rookie** at 5 carries up to **Master** at 300. You get a role and a DM every time you level up, and you can see your level in `/profile`.",
                ],
            },
            {
                "emoji": "tl_lock",
                "title": "AOTR tickets",
                "points": [
                    "Attack on Titan Revolution uses a code instead of a link, so those tickets have **Add code** and **Show code** buttons. Same deal as the links: only you and your helper can see it.",
                ],
            },
        ],
        "outro": "That's it for this one. Have fun!",
        "commands": ["/view", "/mycard team", "/mycard hours", "/profile"],
    },
]


def latest() -> dict:
    return ENTRIES[-1]


def find(version: str) -> dict | None:
    return next((e for e in ENTRIES if e["version"] == version), None)
