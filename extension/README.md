# Pardeh cookies extension

Sends your YouTube cookies to the local Pardeh app so downloads pass YouTube's "confirm you're not a bot" check.
Use a **secondary Google account**: these cookies grant access to that account.

Install (Chrome / Edge): open `chrome://extensions` (or `edge://extensions`), enable Developer mode,
"Load unpacked", choose this `extension` folder.
Install (Firefox): open `about:debugging#/runtime/this-firefox`, "Load Temporary Add-on", choose `manifest.json`.

Then: Pardeh -> Settings -> "Connect browser (cookies)" -> copy the pairing token, click the extension icon,
paste the token once, click "Send YouTube cookies". Only `youtube.com` / `google.com` cookies are read and they are
only sent to `http://127.0.0.1`.
