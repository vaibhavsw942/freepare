"""Premium outline icons. Emojis in the rendered HTML are swapped for inline SVG icons
(24x24, stroke = currentColor), so they look the same on every device and follow the theme."""
import re

I = {
 "home": '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>',
 "map": '<path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2z"/><path d="M9 4v14M15 6v14"/>',
 "file": '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M8 13h8M8 17h6"/>',
 "clipboard": '<rect x="8" y="3" width="8" height="4" rx="1"/><path d="M16 5h2a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h2M9 12h6M9 16h4"/>',
 "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5"/>',
 "star": '<path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>',
 "flame": '<path d="M12 3c1 3 5 5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 0 2 1 3 2 3 0-3-1-6 1-9z"/>',
 "zap": '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
 "check": '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
 "x": '<circle cx="12" cy="12" r="9"/><path d="m9 9 6 6M15 9l-6 6"/>',
 "chart": '<path d="M3 3v18h18"/><path d="M8 17v-5M13 17V8M18 17v-9"/>',
 "trend": '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
 "flask": '<path d="M9 3h6"/><path d="M10 3v6L4.5 19a1.5 1.5 0 0 0 1.3 2.2h12.4a1.5 1.5 0 0 0 1.3-2.2L14 9V3"/><path d="M7.5 15h9"/>',
 "refresh": '<path d="M21 12a9 9 0 0 0-15-6.7L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 15 6.7L21 16"/><path d="M16 16h5v5"/>',
 "ruler": '<path d="M3 17 17 3l4 4L7 21z"/><path d="m7 13 2 2M10 10l2 2M13 7l2 2"/>',
 "code": '<path d="m8 8-5 4 5 4"/><path d="m16 8 5 4-5 4"/><path d="m14 5-4 14"/>',
 "database": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
 "save": '<path d="M5 3h11l4 4v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M7 3v6h8V3"/><rect x="7" y="14" width="10" height="7"/>',
 "layers": '<path d="m12 2 10 5-10 5L2 7z"/><path d="m2 12 10 5 10-5"/><path d="m2 17 10 5 10-5"/>',
 "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
 "rocket": '<path d="M12 15 9 12c1-4 4-8 11-9 0 7-5 10-8 12z"/><path d="M9 12H5l2-4h4"/><path d="M12 15v4l4-2v-3"/><circle cx="15" cy="9" r="1.2"/>',
 "lock": '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
 "unlock": '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.5-2"/>',
 "key": '<circle cx="8" cy="15" r="4"/><path d="m11 12 9-9"/><path d="m16 7 3 3"/>',
 "cloud": '<path d="M7 18a5 5 0 0 1-.5-10A6 6 0 0 1 18 9a4.5 4.5 0 0 1-1 9z"/>',
 "wrench": '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94z"/>',
 "bot": '<rect x="4" y="8" width="16" height="12" rx="3"/><path d="M12 4v4"/><circle cx="12" cy="3" r="1"/><circle cx="9" cy="14" r="1"/><circle cx="15" cy="14" r="1"/><path d="M2 14v2M22 14v2"/>',
 "package": '<path d="M21 8 12 3 3 8v8l9 5 9-5z"/><path d="m3 8 9 5 9-5M12 13v8"/>',
 "container": '<path d="M2 12h15a4 4 0 0 0 4-3"/><path d="M4 12c0 4 3 7 8 7s8-3 8-7"/><rect x="5" y="8" width="3" height="3"/><rect x="9" y="8" width="3" height="3"/><rect x="13" y="8" width="3" height="3"/><rect x="9" y="4" width="3" height="3"/>',
 "bulb": '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-4 10.5c.8.8 1 1.5 1 2.5h6c0-1 .2-1.7 1-2.5A6 6 0 0 0 12 3z"/>',
 "puzzle": '<path d="M10 4a2 2 0 1 1 4 0v2h4v4h-2a2 2 0 1 0 0 4h2v6h-6v-2a2 2 0 1 0-4 0v2H4v-6h2a2 2 0 1 0 0-4H4V6h6z"/>',
 "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2 20c0-3.5 3-6 7-6s7 2.5 7 6"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14c2.5.6 4 2.6 4 6"/>',
 "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.6-7 8-7s8 3 8 7"/>',
 "palette": '<path d="M12 3a9 9 0 1 0 0 18c1.5 0 2-1 1.5-2-.6-1.2.2-2.5 1.5-2.5H17a4 4 0 0 0 4-4C21 7 17 3 12 3z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/><circle cx="15" cy="7.5" r="1"/>',
 "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3A4 4 0 0 0 10 18.7l1-1"/>',
 "diamond": '<path d="M12 3 21 12 12 21 3 12z"/>',
 "dot": '<circle cx="12" cy="12" r="5" fill="currentColor"/>',
 "shield": '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/><path d="m9 12 2 2 4-4"/>',
 "hash": '<path d="M5 9h15M4 15h15M10 3 8 21M16 3l-2 18"/>',
 "brain": '<path d="M9 4a3 3 0 0 0-3 3 3 3 0 0 0-2 5 3 3 0 0 0 2 5 3 3 0 0 0 6 1V4a3 3 0 0 0-3 0z"/><path d="M15 4a3 3 0 0 1 3 3 3 3 0 0 1 2 5 3 3 0 0 1-2 5 3 3 0 0 1-6 1"/>',
 "search": '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
 "compass": '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
 "folder": '<path d="M3 6a2 2 0 0 1 2-2h4l2 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
 "terminal": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9 3 3-3 3M13 15h4"/>',
 "network": '<circle cx="12" cy="12" r="2"/><circle cx="5" cy="6" r="1.8"/><circle cx="19" cy="6" r="1.8"/><circle cx="5" cy="18" r="1.8"/><circle cx="19" cy="18" r="1.8"/><path d="m7 7 3.5 3.5M17 7l-3.5 3.5M7 17l3.5-3.5M17 17l-3.5-3.5"/>',
 "alert": '<path d="M12 3 2 20h20z"/><path d="M12 10v5M12 18v.5"/>',
 "flag": '<path d="M5 21V4M5 4h12l-2 4 2 4H5"/>',
 "message": '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>',
 "book": '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 21V5M9 7h6"/>',
 "scale": '<path d="M12 3v18M6 21h12M5 7h14"/><path d="M5 7l-3 7a3 3 0 0 0 6 0zM19 7l-3 7a3 3 0 0 0 6 0z"/>',
 "sparkles": '<path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
 "shuffle": '<path d="M3 6h4c4 0 6 12 10 12h4M3 18h4c1.5 0 2.7-1.2 3.7-3M14 8c.8-1.2 1.8-2 3-2h4"/><path d="m18 3 3 3-3 3M18 15l3 3-3 3"/>',
 "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"/>',
 "scissors": '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M8.5 8 20 19M8.5 16 20 5"/>',
 "mic": '<rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
 "moon": '<path d="M21 13a9 9 0 1 1-10-10 7 7 0 0 0 10 10z"/>',
 "atom": '<circle cx="12" cy="12" r="1.5"/><ellipse cx="12" cy="12" rx="10" ry="4"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(60 12 12)"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(120 12 12)"/>',
 "phone": '<rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/>',
 "monitor": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 21h8M12 16v5"/>',
 "gamepad": '<path d="M6 8h12a4 4 0 0 1 4 4v3a3 3 0 0 1-5.2 2L15.5 15h-7l-1.3 2A3 3 0 0 1 2 15v-3a4 4 0 0 1 4-4z"/><path d="M8 10.5v3M6.5 12h3"/><circle cx="16" cy="12" r=".7"/>',
 "trophy": '<path d="M8 4h8v6a4 4 0 0 1-8 0z"/><path d="M8 6H4v2a3 3 0 0 0 4 3M16 6h4v2a3 3 0 0 1-4 3M12 14v4M8 21h8M9 18h6"/>',
 "timer": '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2M9 2h6"/>',
 "logout": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5M21 12H9"/>',
 "film": '<rect x="3" y="8" width="18" height="13" rx="2"/><path d="m3 8 3-5 4 5 4-5 4 5"/>',
 "help": '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 1-1 1.7M12 17v.5"/>',
 "bug": '<rect x="8" y="8" width="8" height="12" rx="4"/><path d="M12 8V5M9 5l1.5 2M15 5l-1.5 2M4 12h4M16 12h4M4 19l4-2M20 19l-4-2M5 6l3 2M19 6l-3 2"/>',
 "crown": '<path d="M3 8l4 4 5-7 5 7 4-4-2 11H5z"/>',
 "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 8 3 8H3s3-1 3-8"/><path d="M10 21h4"/>',
 "camera": '<path d="M4 8h3l2-3h6l2 3h3v12H4z"/><circle cx="12" cy="13" r="4"/>',
 "eye": '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
 "coin": '<circle cx="12" cy="12" r="9"/><path d="M14.5 9a3 2.5 0 0 0-5 0c0 3 5 1.5 5 4.5a3 2.5 0 0 1-5 0M12 6v1.5M12 16.5V18"/>',
 "truck": '<path d="M2 6h11v10H2zM13 9h4l4 4v3h-8"/><circle cx="7" cy="18" r="2"/><circle cx="17" cy="18" r="2"/>',
 "leaf": '<path d="M5 20c0-9 5-15 15-16 0 10-6 15-15 16z"/><path d="M5 20c3-5 6-8 10-10"/>',
 "helm": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2"/><path d="M12 3v7M12 14v7M3.5 8l6.5 4M14 12l6.5 4M3.5 16 10 12M14 12l6.5-4"/>',
 "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
 "plug": '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4"/>',
 "wifi": '<path d="M2 9a15 15 0 0 1 20 0M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0"/><circle cx="12" cy="19.5" r="1"/>',
 "lifebuoy": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><path d="m5.6 5.6 3.5 3.5M14.9 14.9l3.5 3.5M18.4 5.6l-3.5 3.5M9.1 14.9l-3.5 3.5"/>',
 "pen": '<path d="M4 20l1-4L17 4a2 2 0 0 1 3 3L8 19z"/>',
 "image": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.8"/><path d="m21 17-5-5-9 8"/>',
 "access": '<circle cx="12" cy="4.5" r="1.8"/><path d="M5 8h14M12 8v6l-3 6M12 14l3 6"/>',
 "briefcase": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V4h6v3M3 13h18"/>',
 "coffee": '<path d="M4 8h13v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM17 10h2a2 2 0 0 1 0 4h-2M7 3v2M11 3v2"/>',
 "type": '<path d="M5 6V4h14v2M12 4v16M9 20h6"/>',
 "waves": '<path d="M2 8c3 0 3-2 5-2s2 2 5 2 3-2 5-2 2 2 5 2M2 14c3 0 3-2 5-2s2 2 5 2 3-2 5-2 2 2 5 2M2 20c3 0 3-2 5-2s2 2 5 2 3-2 5-2 2 2 5 2"/>',
 "tree": '<path d="M12 21v-7"/><circle cx="12" cy="9" r="6"/>',
 "megaphone": '<path d="M3 10v4h4l8 5V5L7 10zM18 9a4 4 0 0 1 0 6"/>',
 "hook": '<path d="M12 3v14M7 12a5 5 0 0 0 10 0M9 6h6"/>',
 "volume": '<path d="M4 9v6h4l5 4V5L8 9zM16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11"/>',
 "cursor": '<path d="m5 3 14 7-6 2-2 6z"/>',
 "heart": '<path d="M12 20s-8-5-8-11a4.5 4.5 0 0 1 8-2.5A4.5 4.5 0 0 1 20 9c0 6-8 11-8 11z"/>',
 "apple": '<path d="M12 7c-2-2-7-1-7 5 0 4 3 9 5 9 1 0 1.5-.5 2-.5s1 .5 2 .5c2 0 5-5 5-9 0-6-5-7-7-5z"/><path d="M12 7c0-2 1-3 3-4"/>',
 "smile": '<circle cx="12" cy="12" r="9"/><path d="M8 14a5 5 0 0 0 8 0M9 9.5v.5M15 9.5v.5"/>',
 "thread": '<path d="M4 20c6 0 4-8 8-8s2-8 8-8"/>',
 "table": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M9 4v16"/>',
 "landmark": '<path d="M3 10 12 4l9 6M5 10v8M9 10v8M15 10v8M19 10v8M3 20h18"/>',
 "upload": '<path d="M12 16V4M7 9l5-5 5 5M4 20h16"/>',
 "activity": '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
 "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
 "circle": '<circle cx="12" cy="12" r="9"/>',
}

# emoji -> icon name (variation selectors are ignored)
M = {}
def _m(name, chars):
    for ch in chars.split():
        M[ch] = name
_m("home", "🏠"); _m("map", "🗺"); _m("file", "📝 📄 📜 🎫"); _m("clipboard", "📋"); _m("target", "🎯")
_m("star", "⭐ 🌟"); _m("flame", "🔥"); _m("zap", "⚡"); _m("check", "✅ ✓ ✔ ☑"); _m("x", "❌ ✗ ✘")
_m("chart", "📊"); _m("trend", "📈"); _m("flask", "🧪"); _m("refresh", "🔄 🔁"); _m("ruler", "📐 📏")
_m("code", "🐍 🟨 🔤 🔷 🟦 💻"); _m("database", "🗃 🗄 🐘"); _m("save", "💾"); _m("layers", "🏗 🧱")
_m("globe", "🌐"); _m("rocket", "🚀"); _m("lock", "🔒 🔐"); _m("unlock", "🔓"); _m("key", "🔑")
_m("cloud", "☁"); _m("wrench", "🔧 🛠 🧰"); _m("bot", "🤖"); _m("package", "📦"); _m("container", "🐳")
_m("bulb", "💡"); _m("puzzle", "🧩"); _m("users", "👥 🤝"); _m("user", "👤 🧑"); _m("palette", "🎨 🖌 🌈")
_m("link", "🔗"); _m("diamond", "🔶 🔹 🔸"); _m("dot", "🟢 🔵 🟣 🔴 🟠 🟡"); _m("shield", "🛡"); _m("hash", "🔢")
_m("brain", "🧠"); _m("search", "🔍 🔎"); _m("compass", "🧭"); _m("folder", "📁 🗂"); _m("terminal", "🐧 ⌨ 🖥")
_m("network", "🕸 🕷 🦈"); _m("alert", "🚨 ⚠"); _m("flag", "🚩"); _m("message", "💬 🗣"); _m("book", "📚 📖 📘")
_m("scale", "⚖"); _m("sparkles", "✨ 🧹 💉 🎉 👋 🧬"); _m("shuffle", "🔀"); _m("settings", "⚙"); _m("scissors", "✂")
_m("mic", "🎤"); _m("moon", "🌓 🌙"); _m("sun", "☀ 🌞"); _m("atom", "⚛"); _m("phone", "📱 📲"); _m("monitor", "🪟")
_m("gamepad", "🎮 🕹"); _m("trophy", "🏆"); _m("timer", "⏱ ⏰"); _m("logout", "🚪"); _m("film", "🎬")
_m("help", "❓ ❔"); _m("bug", "🐞 🐛"); _m("crown", "👑"); _m("bell", "🔔"); _m("camera", "📷")
_m("eye", "👁"); _m("coin", "💰"); _m("truck", "🚚"); _m("leaf", "🌿 🍃"); _m("helm", "☸"); _m("mail", "📧 📨")
_m("plug", "🔌"); _m("wifi", "📡 📶"); _m("lifebuoy", "🛟"); _m("pen", "✍"); _m("image", "🖼 🏞"); _m("access", "♿")
_m("briefcase", "💼"); _m("coffee", "☕"); _m("waves", "🌊 🌬"); _m("tree", "🌳"); _m("megaphone", "📢")
_m("hook", "🪝"); _m("volume", "🔊"); _m("cursor", "🖱"); _m("heart", "💙 ❤"); _m("apple", "🍎")
_m("smile", "🎭 🤗 🥒"); _m("thread", "🧵"); _m("table", "🐼"); _m("landmark", "🏛"); _m("upload", "📤")
_m("activity", "🏃"); _m("circle", "🕳")

COLOR = {"star": "i-gold", "flame": "i-fire", "check": "i-ok", "x": "i-bad", "alert": "i-warn",
         "flag": "i-bad", "zap": "i-gold", "crown": "i-gold", "trophy": "i-gold"}

EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF☀-➿⌀-⏿⭐⬆]️?‍?")
SKIP = ("script", "style", "title", "textarea", "option", "select")
TAG_RE = re.compile(r"(<[^>]*>)")


def svg(name, cls=""):
    c = f"ic ic-{name} {COLOR.get(name, '')} {cls}".strip()
    return (f'<svg class="{c}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{I[name]}</svg>')


def _sub(m):
    key = m.group(0).replace("️", "").replace("‍", "")
    return svg(M.get(key, "sparkles"))


def replace_emojis(html):
    out, skip = [], None
    for tok in TAG_RE.split(html):
        if tok.startswith("<"):
            low = tok[1:].lstrip("/").split(None, 1)[0].rstrip(">").lower() if len(tok) > 1 else ""
            if skip is None and not tok.startswith("</") and low in SKIP:
                skip = low
            elif skip and tok.startswith("</") and low == skip:
                skip = None
            out.append(tok)
        else:
            out.append(tok if skip else EMOJI_RE.sub(_sub, tok))
    return "".join(out)


def install(app):
    @app.after_request
    def swap_emojis(resp):
        if resp.mimetype == "text/html" and not resp.direct_passthrough and resp.status_code != 304:
            resp.set_data(replace_emojis(resp.get_data(as_text=True)))
        return resp
